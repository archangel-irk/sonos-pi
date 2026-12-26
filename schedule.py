"""What the screen shows at a moment: the cover, a saver, or nothing. Only rules, no hardware.

    - Music plays: the cover.
    - Spotify on the PC plays, and the chosen saver moves with the music: the cover for some seconds
      after a new track, then that saver. A Sonos speaker gives nobody its sound, so there it is the cover.
    - Silence: the cover, after some minutes the saver, later darkness.
    - The knob is turned: the cover with the volume for some seconds, then what was there before.
    - A saver is tried out from the PC: that saver for a minute, even if music plays.

Nobody calls this file when the time has come. at() says what is right now and how long it stays
right, and the display thread sleeps for so long.
"""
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
        self._silent_since = 0.0
        self._touched_at = -NEVER
        self._trying = None             # the saver that is tried out
        self._try_until = -NEVER

    def show(self, now, is_playing, is_heard=False):
        """There is a source, and something about it is new. is_heard: we can get its sound."""
        if self._is_playing or not self._is_there:
            self._silent_since = now    # if it is silent at all, the silence begins here
        if is_playing and not self._is_playing:
            self.touch(now)             # the music that was started now is more important
        self._is_there, self._is_playing, self._is_heard = True, is_playing, is_heard

    def nothing_to_show(self):
        self._is_there = self._is_playing = False

    def touch(self, now):
        """The knob was turned, or there is something new to see."""
        self._touched_at = now
        self._try_until = -NEVER

    def try_out(self, now, saver):
        """saver: its name, or None: enough, show the cover."""
        if saver is None:
            self.touch(now)
        else:
            self._trying, self._try_until = saver, now + TRY_OUT_FOR

    def at(self, now):
        """Return (COVER, SAVER or DARK; the name of the saver; seconds until the next change)."""
        if now < self._try_until:
            return SAVER, self._trying, self._try_until - now
        if not self._is_there:
            return DARK, None, NEVER
        saver = self.settings.saver
        cover_until = self._touched_at + COVER_FOR
        if self._is_playing:
            if not (self._is_heard and saver and savers.wants_sound(saver, self.settings.options_of(saver))):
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
