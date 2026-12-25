"""Which PCs may talk to the controller.

A new PC asks, its name appears on the screen, and a person answers with the knob: right is yes,
left is no. Then the PC gets a token, a long random word that it shows on every later connection.
So nobody types a password, and only somebody who stands next to the controller can say yes.

The file keeps a hash of each token, not the token: from the hash nobody can get the token back.
"""
import hashlib
import hmac
import json
import os
import pathlib
import queue
import secrets
import threading
import time

WAIT_FOR_ANSWER = 60  # seconds
# The question can appear while somebody is turning the volume. That turn is not an answer.
TOO_EARLY = 1.5       # seconds

_folder = os.environ.get("STATE_DIRECTORY")
_file = pathlib.Path(_folder) / "pcs.json" if _folder else None


class Pairing:
    def __init__(self, on_question):
        """on_question() is called when a question appears or goes away; see asking."""
        self._on_question = on_question
        self._one_at_a_time = threading.Lock()
        self._answers = queue.SimpleQueue()
        self._asked_at = 0.0
        self._hashes = _load()  # {name of the PC: hash of its token}
        self.asking = None      # the name of the PC that waits for an answer

    def knows(self, token):
        if not isinstance(token, str):
            return False
        # compare_digest takes the same time for every wrong token, so time gives no hints.
        return any([hmac.compare_digest(_hash(token), known) for known in self._hashes.values()])

    def ask(self, name):
        """Wait for a person. Return a token for the new PC, or None: refused."""
        if not self._one_at_a_time.acquire(blocking=False):
            return None
        try:
            self._answers = queue.SimpleQueue()  # nothing left from an earlier question
            self._asked_at = time.monotonic()
            self.asking = name
            self._on_question()
            allowed = self._answers.get(timeout=WAIT_FOR_ANSWER)
        except queue.Empty:
            allowed = False
        finally:
            self.asking = None
            self._one_at_a_time.release()
            self._on_question()
        return self._new_token(name) if allowed else None

    def answer(self, steps):
        """The knob was turned. Return True if the turn belongs to the question, not to the volume."""
        if self.asking is None:
            return False
        if time.monotonic() - self._asked_at > TOO_EARLY:
            self._answers.put(steps > 0)
        return True

    def _new_token(self, name):
        token = secrets.token_urlsafe(32)
        self._hashes = {**self._hashes, name: _hash(token)}
        if _file is not None:
            _file.write_text(json.dumps(self._hashes))
        return token


def _hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def _load():
    try:
        return {str(name): str(known) for name, known in json.loads(_file.read_text()).items()}
    except Exception:  # no PC was paired yet, or this is a test
        return {}
