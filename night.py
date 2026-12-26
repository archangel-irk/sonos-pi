"""The night: from one hour to another neither the screen nor the light in the knob is brighter than was chosen.

A thread of its own looks at the clock, so nobody else has to know what time it is.
"""
import threading
import time

LOOK_EVERY = 10  # seconds. The board has no battery: after a start its clock is wrong until the network is there
SHOWN_FOR = 5    # seconds

DAY = 100        # percent

_changed = threading.Condition()  # guards the lines below and wakes the thread
_is_on = False
_begins, _ends = 0, 0             # hours of the day
_brightness = DAY
_shown_until = 0.0


def use(is_on, begins, ends, brightness):
    global _is_on, _begins, _ends, _brightness
    with _changed:
        _is_on, _begins, _ends, _brightness = is_on, begins, ends, brightness
        _changed.notify()


def show():
    """For a moment it is night at any time: whoever chooses its brightness by day wants to see it."""
    global _shown_until
    with _changed:
        _shown_until = time.monotonic() + SHOWN_FOR
        _changed.notify()


def is_night(hour, begins, ends):
    """Most nights go over midnight: 23 to 10."""
    return begins <= hour < ends if begins < ends else hour >= begins or hour < ends


def start(on_change):
    """on_change(brightest): percent, called whenever it is another one."""
    threading.Thread(target=_loop, args=(on_change,), name="night", daemon=True).start()


def _loop(on_change):
    told = None
    while True:
        with _changed:
            shown_for = _shown_until - time.monotonic()
            is_now = _is_on and (shown_for > 0 or is_night(time.localtime().tm_hour, _begins, _ends))
            brightest = _brightness if is_now else DAY
            if brightest == told:
                _changed.wait(shown_for if shown_for > 0 else LOOK_EVERY)
                continue
        on_change(brightest)
        told = brightest
