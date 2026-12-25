"""One connection with the program on the PC: messages both ways, each is one line of JSON.

    {"type": "volume", "steps": 3}

Lines of text can be read by eye and typed by hand (`nc sonosc.local 7373`), and every language
has JSON. Which messages exist is in pc.py.
"""
import json
import queue
import socket
import threading


class Link:
    def __init__(self, connection, timeout):
        """timeout: seconds of silence after which the other side counts as gone."""
        connection.settimeout(timeout)
        # Without this the system holds a small message back, hoping to add more to it.
        connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self._connection = connection
        self._lines = connection.makefile("rb")
        self._outbox = queue.SimpleQueue()
        threading.Thread(target=self._write, name="link", daemon=True).start()

    def read(self, longest):
        """Wait for the next message. longest: bytes; without a limit a stranger could fill the memory."""
        line = self._lines.readline(longest + 1)
        if not line:
            raise ConnectionError("closed by the other side")
        if not line.endswith(b"\n"):
            raise ValueError("a message is too long or cut short")
        message = json.loads(line)
        if not isinstance(message, dict):
            raise ValueError("a message is not an object")
        return message

    def send(self, **message):
        """Never waits: the caller may be the knob's thread, and the network can be slow."""
        self._outbox.put(message)

    def is_free(self):
        """True: everything was sent. A picture that can be left out is not put into a queue."""
        return self._outbox.empty()

    def close(self):
        """Send what is still waiting, then hang up."""
        self._outbox.put(None)

    def drop(self):
        """Hang up now. A thread that waits in read() wakes up with an error."""
        try:
            self._connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass  # it is closed already

    def _write(self):
        try:
            while (message := self._outbox.get()) is not None:
                self._connection.sendall(json.dumps(message).encode() + b"\n")
        except OSError:
            pass  # the reader notices the same and says it
        finally:
            self.drop()
            self._connection.close()
