"""Spotify on the PC. A small program there (the folder windows/) connects to us and reports.

The PC calls the controller, not the other way round: so nothing has to be opened in the firewall
of Windows, and a PC that is switched off is simply a connection that is not there.

    From the PC
    hello     name, token                      always the first message
    state     running, playing, volume, muted
    cover     image                            base64 or null
    show      source                           "auto", "pc" or "sonos"
    pin       speaker                          the only Sonos speaker to show, null: the one that plays
    settings  saver, saver_after, dark_after, options, controller    see settings.py; only what is new is enough
    try_out   saver                            show it for a minute, null: enough
    watch     on                               the window is open: send what is on our screen
    sound     samples                          what Spotify plays now, see _samples()
    log       text                             for our journal
    journal                                    send it
    restart                                    begin anew
    ping                                       every five seconds

    To the PC
    welcome   token                            a new one, or null: the old one is good
    waiting                                    for the person at the knob
    refused
    volume    steps                            the knob was turned
    screen    source, manual, online, now, volume, muted, speaker, speakers, pinned
    settings  saver, saver_after, dark_after, savers, controller    with all options, to choose from
    films     films                            of the savers, by name: each a WebP in base64
    mirror    image                            a JPEG in base64, null: our screen is dark
    listen    on                               a saver moves with the music: send the sound
    journal   text                             what we have printed lately
    look_for_update                            there is a new version of the program
    pong
"""
import base64
import socket
import threading
import time

import numpy

import covers
import journal
import savers
from link import Link
from savers import sound
from source import Source

PORT = 7373
HELLO_WITHIN = 5       # seconds
SILENCE_IS_GONE = 30   # seconds; a PC that lost its power does not say goodbye
STRANGERS_AT_ONCE = 4  # connections that did not say who they are yet

LONGEST_HELLO = 1000               # bytes
LONGEST_MESSAGE = 4 * 1024 * 1024  # a cover is by far the largest


class PcSource(Source):
    def __init__(self, pairing, on_change, on_pick, on_pin, on_settings, on_try_out, on_watch, on_restart):
        """The last six are called when somebody uses the program on the PC:

        on_pick(source), on_pin(speaker), on_settings(values), on_try_out(saver), on_watch(on), on_restart().
        """
        super().__init__(on_change)
        self._pairing = pairing
        self._on_pick = on_pick
        self._on_pin = on_pin
        self._on_settings = on_settings
        self._on_try_out = on_try_out
        self._on_watch = on_watch
        self._on_restart = on_restart
        self._said = None
        self._was_playing = None  # Spotify, when we heard of it last. None: we never did
        self._link = None       # the PC that is connected now
        self._facts = {}        # what the PC should know about us: {"screen": {...}, "settings": {...}}
        self._facts_lock = threading.Lock()  # guards the two lines above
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
        now = self._playback
        changes = now.volume is not None and max(0, min(100, now.volume + steps)) != now.volume
        if now.muted or changes:  # version 0.2.1 of the program answers only if the turn changed something
            # First this, or the answer could be faster. While several turns wait, the oldest one counts.
            self._update(asked_at=now.asked_at or time.monotonic())
        self._send(type="volume", steps=steps)

    def look_for_update(self):
        """The program does it by itself, but only every few hours."""
        self._send(type="look_for_update")

    def _send(self, **message):
        """To the PC, if it is there. Otherwise nobody needs the message any more."""
        link = self._link
        if link is not None:
            link.send(**message)

    def tell(self, kind, **fact):
        """kind: "screen", "settings", "films" or "listen". The program gets it also if it connects only later."""
        with self._facts_lock:
            if fact == self._facts.get(kind):
                return  # called for every step of the knob, and it is news only sometimes
            self._facts[kind] = fact
            if self._link is not None:
                self._link.send(type=kind, **fact)

    def show(self, picture):
        """The picture of our screen for the window, see mirror.py. Return False if it did not go out."""
        link = self._link
        # While an older picture is still on its way, this one would only make everything late.
        if link is None or not link.is_free():
            return False
        link.send(type="mirror", image=picture and base64.b64encode(picture).decode())
        return True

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
            with self._facts_lock:
                was_the_pc = self._link is link
                if was_the_pc:
                    self._link = None
            if was_the_pc:
                self._on_watch(False)
                self._update(online=False, playing=False, asked_at=0)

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
        with self._facts_lock:
            old, self._link = self._link, link
            for kind, fact in self._facts.items():
                link.send(type=kind, **fact)
        if old is not None:
            self._on_watch(False)  # its window was perhaps closed since; an open one says so next
            old.drop()

    def _handle(self, link, message):
        kind = message["type"]
        if kind == "state":
            running = bool(message["running"])
            playing = running and bool(message["playing"])
            self._say("Spotify " + ("is playing" if playing else "is paused" if running else "is closed"))
            if playing and self._was_playing is False:
                # It was closed or paused, so somebody started this music just now. source.py knows that
                # only of a player that was online before.
                self._update(online=True)
            self._was_playing = playing
            self._update(online=running, playing=playing,
                         volume=_percent(message["volume"]), muted=bool(message["muted"]), asked_at=0)
        elif kind == "cover":
            image = message["image"]
            self._update(cover=covers.from_spotify(base64.b64decode(image)) if image else None)
        elif kind == "show":
            self._on_pick(str(message["source"]))
            self._answer(link, "screen")
        elif kind == "pin":
            self._on_pin(message["speaker"])
            self._answer(link, "screen")
        elif kind == "settings":
            self._on_settings(message)
            self._answer(link, "settings")
        elif kind == "try_out":
            saver = message["saver"]
            if saver is None or saver in savers.CHOICES:
                self._on_try_out(saver)
        elif kind == "watch":
            self._on_watch(bool(message["on"]))
        elif kind == "sound":
            sound.put(_samples(message["samples"]))
        elif kind == "log":
            print("PC: {}".format(_printable(message["text"], 500)))
        elif kind == "journal":
            # It can take seconds, and until then nobody would read what the PC says about the volume.
            threading.Thread(target=lambda: link.send(type="journal", text=journal.read()),
                             name="journal", daemon=True).start()
        elif kind == "restart":
            print("The PC asks for a new start")
            self._on_restart()
        elif kind == "ping":
            link.send(type="pong")
        # Anything else is from a newer program that knows more than we do.

    def _answer(self, link, kind):
        """Always an answer, even if the choice changed nothing: the program already shows what was
        clicked, and this puts it right."""
        with self._facts_lock:
            fact = self._facts.get(kind, {})
        link.send(type=kind, **fact)

    def _say(self, message):
        """The state comes with every step of the volume, the journal needs only the news."""
        if message != self._said:
            print(message)
            self._said = message


def _samples(text):
    """The newest 1024 samples, one channel, 24000 a second, 16 bits each. Return them from -1 to 1.

    One message begins before the last one ended, so a saver always has enough to look at."""
    data = base64.b64decode(text)
    if len(data) != 2 * sound.SAMPLES:
        raise ValueError("a piece of sound has the wrong length")
    return numpy.frombuffer(data, "<i2").astype(numpy.float32) / 32768


def _percent(value):
    return None if value is None else max(0, min(100, int(value)))


def _printable(text, longest):
    """Text from outside goes to the screen and the journal: no line breaks, no control codes."""
    return "".join(letter if letter.isprintable() else " " for letter in str(text)[:longest])
