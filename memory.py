"""Remember a few facts through a power cut: the volume, so the knob has a colour before a speaker is
found, and what played last, so that after a restart in silence the knob turns the same speaker.

systemd makes the folder and passes its name (StateDirectory= in sonosd.service). Without systemd,
in a test, nothing is remembered.
"""
import json
import os
import pathlib
import threading

SAVE_AFTER = 5  # seconds without a change: one turn of the knob is one write to the SD card

_folder = os.environ.get("STATE_DIRECTORY")
_file = pathlib.Path(_folder) / "memory.json" if _folder else None

_lock = threading.Lock()
_timer = None
_last = None       # what was remembered last
_unsaved = None    # the same until it is written


def load():
    """Return the facts by name, or nothing: the first run, a test, or a file cut short by the power."""
    try:
        return dict(json.loads(_file.read_text()))
    except Exception:
        return {}


def remember(**facts):
    global _timer, _last, _unsaved
    with _lock:
        if _last == facts:
            return
        _last = _unsaved = facts
        if _timer is not None:
            _timer.cancel()
        _timer = threading.Timer(SAVE_AFTER, save)
        _timer.daemon = True  # do not keep a finished program alive
        _timer.start()


def save():
    """Write now what still waits. The program calls it before it ends."""
    global _unsaved
    with _lock:
        if _file is None or _unsaved is None:
            return
        try:
            _file.write_text(json.dumps(_unsaved))
            _unsaved = None
        except OSError as error:
            print("Nothing remembered: {!r}".format(error))
