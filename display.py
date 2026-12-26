"""Decides with schedule.py what is on the screen now, draws it and gives it to panel.py.

One thread draws. The functions other files call only write down what they want and wake that thread,
so fast turns of the knob collapse into the latest number instead of queueing up. Only close() goes to
the panel directly, because the program ends right after it.
"""
import contextlib
import threading
import time
from dataclasses import dataclass, replace

from PIL import Image

import panel
import savers
from savers import pixels
from schedule import COVER, DARK, NEVER, SAVER, Schedule
from settings import Settings
from volume_ring import NO_COVER, VolumeRing


@dataclass(frozen=True)
class _Frame:
    cover: Image.Image | None
    volume: int | None
    muted: bool
    source: str | None
    asked_at: float = 0


_changed = threading.Condition()  # guards the lines below and wakes the thread
_schedule = Schedule(Settings())
_frame = _Frame(None, None, False, None)  # what to draw when it is the cover's turn
_ring = VolumeRing()                      # what lies over the cover while the volume changes
_is_new = False
_brightest = 100                          # percent, less at night

_on_change = lambda what, needs_sound: None  # noqa: E731 - replaced by listen()


def listen(on_change):
    """on_change(what, needs_sound) is called when the screen goes over to COVER, SAVER or DARK.

    needs_sound: there is a saver that moves with the music, and there is music, see savers/sound.py."""
    global _on_change
    _on_change = on_change


def show(cover, volume, muted, source, is_playing, asked_at=0):
    """asked_at: see playback.py."""
    global _frame
    frame = _Frame(cover, volume, muted, source, asked_at)
    with _news() as now:
        _schedule.show(now, is_playing, is_heard=source == "pc")
        if frame != _frame:
            _schedule.news(now)
            if replace(frame, cover=_frame.cover) != _frame:
                _ring.appear(now)
            _frame = frame


def turn_off():
    """There is nothing to show: every source is switched off."""
    with _news() as now:
        _schedule.nothing_to_show(now)


def wake():
    """The knob is being turned: show the volume, even if it did not change (0 or 100)."""
    with _news() as now:
        _schedule.touch(now)
        _ring.appear(now)


def use(settings):
    with _news():
        _schedule.settings = settings


def dim(brightest):
    """brightest: percent. The lamp never gets brighter than that."""
    global _brightest
    with _news():
        _brightest = brightest


def try_out(saver):
    """Show this saver now for a while. None: enough."""
    with _news() as now:
        _schedule.try_out(now, saver)


close = panel.close


@contextlib.contextmanager
def _news():
    """Whatever is changed inside "with _news()", the thread looks at it right after."""
    global _is_new
    with _changed:
        yield time.monotonic()
        _is_new = True
        _changed.notify()


def _loop():
    global _is_new
    drawn = None        # the picture on the panel, None: something else
    cover = None        # the cover in that picture
    bare = None         # the same cover without the ring, ready for the panel
    film = None         # the saver that is running
    told = DARK, False  # the last words to _on_change
    look_again = NEVER  # the moment when something is due, even without news
    brightness = {COVER: 100, DARK: 0}
    while True:
        with _changed:
            if not _is_new:
                _changed.wait(None if look_again == NEVER else max(0, look_again - time.monotonic()))
            _is_new = False
            now = time.monotonic()
            what, saver, lasts = _schedule.at(now)
            settings = _schedule.settings
            has_sound = _schedule.has_sound
            brightest = _brightest
            frame = _frame
        look_again = now + lasts
        needs_sound = False

        try:
            if what == SAVER:
                options = settings.options_of(saver)
                brightness[SAVER] = options.pop(savers.BRIGHTNESS.id)
                needs_sound = has_sound and savers.wants_sound(saver, options)
                if film is None or film.name != saver:
                    film = _Film(saver, options)
                elif film.options != options:
                    film = _Film(saver, options, film)
                drawn = None
                look_again = min(look_again, film.play())
            else:
                film = None  # it may not be needed for hours: free its memory
            if what == COVER:
                image, lasts = _ring.draw(frame.cover, frame.volume, frame.muted, frame.source, now, frame.asked_at)
                look_again = min(look_again, now + lasts)
                if image is not drawn:
                    if bare is None or cover is not frame.cover:
                        cover, bare = frame.cover, pixels.pack(frame.cover or NO_COVER)
                    # The window on the PC draws a ring of its own around this picture. Two would be odd.
                    panel.show(pixels.pack(image), seen=bare)
                    drawn = image
            panel.light(min(brightness[what], brightest))
        except Exception as error:
            # A dead thread would leave the screen frozen until somebody notices.
            print("Display failed: {!r}".format(error))
            film = drawn = None
            look_again = min(look_again, now + 1)

        if (what, needs_sound) != told:
            told = what, needs_sound
            _on_change(what, needs_sound)


class _Film:
    """A saver that is running.

    Each frame is drawn ahead of its time and then waits for its moment. If it were shown as soon as it
    is ready, a frame that took longer to draw would come late, and the eye sees such uneven steps as jerks.
    """
    def __init__(self, name, options, before=None):
        """before: the film of the same saver with other options. The new one goes on from there, so a new
        colour does not begin with an empty screen."""
        self.name, self.options = name, options
        self._saver = savers.find(name)(**options)
        self._due = time.monotonic()
        self.started = before.started if before else self._due
        if before and hasattr(self._saver, "go_on_from"):
            self._saver.go_on_from(before._saver)
        self._next = self._saver.frame(self._due - self.started)

    def play(self):
        """Show the next frame if its time has come. Return the moment to come back."""
        now = time.monotonic()
        if now >= self._due:
            panel.show(self._next)
            # After a delay it goes on from now, it does not hurry through what was missed.
            self._due = max(self._due + 1 / self._saver.FPS, now)
            self._next = self._saver.frame(self._due - self.started)
        return self._due


threading.Thread(target=_loop, name="display", daemon=True).start()
