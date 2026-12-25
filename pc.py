"""Spotify on the PC. A small program there (the folder windows/) connects to us and reports.

The PC calls the controller, not the other way round: so nothing has to be opened in the firewall
of Windows, and a PC that is switched off is simply a connection that is not there.

    From the PC                                            To the PC
    hello  name, token        always the first message     welcome  token   (a new one, or null)
    state  running, playing, volume, muted                 waiting          ask a person at the knob
    cover  image              base64 or null               refused
    show   source             "auto", "pc" or "sonos"      volume   steps   the knob was turned
    log    text               for our journal              screen   source, manual, online
    ping                      every ten seconds            pong
"""
import base64
import socket
import threading

import covers
from link import Link
from source import Source

PORT = 7373
HELLO_WITHIN = 5       # seconds
SILENCE_IS_GONE = 30   # seconds; a PC that lost its power does not say goodbye
STRANGERS_AT_ONCE = 4  # connections that did not say who they are yet

LONGEST_HELLO = 1000               # bytes
LONGEST_MESSAGE = 4 * 1024 * 1024  # a cover is by far the largest


class PcSource(Source):
    def __init__(self, pairing, on_change, on_pick):
        """on_pick(name): somebody chose a source on the PC."""
        super().__init__(on_change)
        self._pairing = pairing
        self._on_pick = on_pick
        self._said = None
        self._link = None       # the PC that is connected now
        self._screen = None     # what the PC should know about our screen
        self._screen_lock = threading.Lock()  # guards the two lines above
        self._strangers = threading.BoundedSemaphore(STRANGERS_AT_ONCE)

    def run(self, port=PORT):
        """Wait for connections. Never returns."""
        # The empty address is every IPv4 address of this board. IPv6 is left out on purpose: such
        # an address could be reached from outside the home.
        with socket.create_server(("", port)) as server:
            self.port = server.getsockname()[1]
            print("Waiting for the PC on port {}".format(self.port))
            while True:
                connection, address = server.accept()
                if self._strangers.acquire(blocking=False):
                    threading.Thread(target=self._talk, args=(connection, address[0]),
                                     name="pc", daemon=True).start()
                else:
                    connection.close()

    def change_volume(self, steps):
        """Called from the knob's thread. The PC changes the volume and reports the new one."""
        link = self._link
        if link is not None:
            link.send(type="volume", steps=steps)

    def tell_screen(self, source, manual, online):
        """What is on our screen, so that the program can show the same."""
        screen = {"source": source, "manual": manual, "online": online}
        with self._screen_lock:
            if screen == self._screen:
                return  # called for every step of the knob, and it is news only sometimes
            self._screen = screen
            if self._link is not None:
                self._link.send(type="screen", **screen)

    def _talk(self, connection, address):
        """One connection from its first message to its end."""
        link = Link(connection, SILENCE_IS_GONE)
        try:
            try:
                name = self._let_in(link)
            finally:
                self._strangers.release()
            if name is None:
                print("Refused a PC at {}".format(address))
                return
            print("{} is connected from {}".format(name, address))
            self._become(link)
            while True:
                message = link.read(LONGEST_MESSAGE)
                if self._link is not link:
                    return  # the PC connected again, this is its old connection
                self._handle(link, message)
        except Exception as error:
            print("Connection with {} is over: {!r}".format(address, error))
        finally:
            link.close()
            with self._screen_lock:
                was_the_pc = self._link is link
                if was_the_pc:
                    self._link = None
            if was_the_pc:
                self._update(online=False, playing=False)

    def _let_in(self, link):
        """Return the name of the PC, or None if it may not talk to us."""
        # The time limit of the link is for each piece of a message. A stranger who sends one letter
        # at a time would stay for hours, so the whole hello has a limit too.
        too_slow = threading.Timer(HELLO_WITHIN, link.drop)
        too_slow.daemon = True
        too_slow.start()
        try:
            hello = link.read(LONGEST_HELLO)
        finally:
            too_slow.cancel()
        if hello["type"] != "hello":
            raise ValueError("the first message is not a hello")
        name = _printable(hello["name"], 15)  # as long as Windows allows
        if self._pairing.knows(hello.get("token")):
            link.send(type="welcome", token=None)
            return name
        link.send(type="waiting")
        token = self._pairing.ask(name)
        if token is None:
            link.send(type="refused")
            return None
        link.send(type="welcome", token=token)
        return name

    def _become(self, link):
        """From now on this link is the PC. The newest wins: the old one may be dead already."""
        with self._screen_lock:
            old, self._link = self._link, link
            if self._screen is not None:
                link.send(type="screen", **self._screen)
        if old is not None:
            old.drop()

    def _handle(self, link, message):
        kind = message["type"]
        if kind == "state":
            running = bool(message["running"])
            self._say("Spotify " + ("is playing" if running and message["playing"] else
                                    "is paused" if running else "is closed"))
            self._update(online=running, playing=running and bool(message["playing"]),
                         volume=_percent(message["volume"]), muted=bool(message["muted"]))
        elif kind == "cover":
            image = message["image"]
            self._update(cover=covers.from_spotify(base64.b64decode(image)) if image else None)
        elif kind == "show":
            self._on_pick(str(message["source"]))
            # Always an answer, even if the choice changed nothing: the menu on the PC already
            # shows what was clicked, and this puts it right.
            link.send(type="screen", **self._screen)
        elif kind == "log":
            print("PC: {}".format(_printable(message["text"], 500)))
        elif kind == "ping":
            link.send(type="pong")
        # Anything else is from a newer program that knows more than we do.

    def _say(self, message):
        """The state comes with every step of the volume, the journal needs only the news."""
        if message != self._said:
            print(message)
            self._said = message


def _percent(value):
    return None if value is None else max(0, min(100, int(value)))


def _printable(text, longest):
    """Text from outside goes to the screen and the journal: no line breaks, no control codes."""
    return "".join(letter if letter.isprintable() else " " for letter in str(text)[:longest])
