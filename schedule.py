"""What the screen shows at a moment: the cover, a saver, or nothing. Only rules, no hardware.

    - Music plays: the cover.
    - Spotify on the PC plays, and the chosen saver moves with the music: the cover for some seconds
      after a new track, then that saver. A Sonos speaker gives nobody its sound, so there it is the cover.
    - Silence: the cover, after some minutes the saver, later darkness.
    - The knob is turned: the cover with the volume for some seconds, then what was there before; from
      the dark, the saver until it is dark again.
    - Something else is new, a volume from the phone or a PC that went to sleep: the cover for some
      seconds too, but it does not put off the darkness.
    - A saver is tried out from the PC: that saver for a minute, even if music plays.

The saver can be drawn by lot: then it is another one each time.

Nobody calls this file when the time has come. at() says what is right now and how long it stays
right, and the display thread sleeps for so long.
"""
import random

import savers

COVER, SAVER, DARK = "cover", "saver", "dark"

COVER_FOR = 5      # seconds, after a turn of the knob or a new track, before a saver may come (back)
TRY_OUT_FOR = 60   # seconds
NEVER = float("inf")


class Schedule:
    def __init__(self, settings):
        self.settings = settings
        self._is_there = False          # False: every source is switched off
        self._is_playing = False
        self._is_heard = False          # True: the sound of the music comes to us
        self._silent_since = None       # None: we just started and know nothing
        self._touched_at = -NEVER       # by a person
        self._news_at = -NEVER
        self._trying = None             # the saver that is tried out
        self._try_until = -NEVER
        self._drawn = None              # by lot, for as long as it is on the screen
        self._drawn_before = None

    @property
    def has_sound(self):
        """Music plays, and we can get its sound."""
        return self._is_playing and self._is_heard

    def show(self, now, is_playing, is_heard=False):
        """There is a source. is_heard: we could get its sound."""
        if is_playing and not self._is_playing:
            self.touch(now)             # the music that was started now is more important
        self._follow_silence(now, is_playing)
        self._is_there, self._is_heard = True, is_heard

    def nothing_to_show(self, now):
        self._follow_silence(now, is_playing=False)
        self._is_there = False

    def _follow_silence(self, now, is_playing):
        if self._is_playing or self._silent_since is None:
            self._silent_since = now    # if it is silent at all, the silence begins here
        self._is_playing = is_playing

    def touch(self, now):
        """Somebody turned the knob, or chose what to see."""
        self._touched_at = self._news_at = now
        self._try_until = -NEVER

    def news(self, now):
        """There is something new to see."""
        self._news_at = now

    def try_out(self, now, saver):
        """saver: its name, or None: enough, show the cover."""
        if saver is None:
            self.touch(now)
        else:
            self._trying, self._try_until = saver, now + TRY_OUT_FOR
            self._drawn = None          # a second click draws another one

    def at(self, now):
        """Return (COVER, SAVER or DARK; the name of the saver; seconds until the next change)."""
        what, saver, lasts = self._plan(now)
        if what != SAVER:
            self._drawn = None
        elif saver == savers.RANDOM:
            saver = self._draw()
        return what, saver, lasts

    def _draw(self):
        """While we can hear the music, only from those that move with it."""
        if self._drawn is None:
            fitting = [name for name in savers.NAMES if name != self._drawn_before
                       and (not self.has_sound or self._moves(name))]
            self._drawn = self._drawn_before = random.choice(fitting)
        return self._drawn

    def _moves(self, saver):
        """Does it move with the music?"""
        return saver == savers.RANDOM or savers.wants_sound(saver, self.settings.options_of(saver))

    def _plan(self, now):
        if now < self._try_until:
            return SAVER, self._trying, self._try_until - now
        if not self._is_there:
            return DARK, None, NEVER
        saver = self.settings.saver
        cover_until = self._news_at + COVER_FOR
        if self._is_playing:
            if not (self.has_sound and saver and self._moves(saver)):
                return COVER, None, NEVER
            if now < cover_until:
                return COVER, None, cover_until - now
            return SAVER, saver, NEVER

        # 0 minutes is the choice "never".
        dark_after = self.settings.dark_after * 60 or NEVER
        dark_at = max(self._silent_since, self._touched_at) + dark_after
        saver_at = self._silent_since + self.settings.saver_after * 60 if saver else dark_at
        cover_until = max(min(saver_at, dark_at), cover_until)
        if now < cover_until:
            return COVER, None, cover_until - now
        if saver and now < dark_at:
            return SAVER, saver, dark_at - now
        return DARK, None, NEVER
