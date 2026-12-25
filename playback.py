"""What a source of music is doing right now, in one small record.

The speaker fills it in, the screen and the light only read it. It is frozen: nobody changes a
record that is already in use, a change is always a new record. So two threads can hold the same
one without locks, and "did anything change?" is a plain comparison.
"""
from dataclasses import dataclass

from PIL import Image


@dataclass(frozen=True)
class Playback:
    online: bool = False              # False: switched off or unreachable, the rest is stale
    playing: bool = False
    started_at: float = 0             # time.monotonic() of the moment it began to play, 0: not known
    leads: bool = True                # False: a Sonos speaker in a group that repeats what another one plays
    volume: int | None = None         # 0..100, None: not known yet
    muted: bool = False
    asked_at: float = 0               # time.monotonic() of a turn that the player has not confirmed, 0: it has
    cover: Image.Image | None = None  # already the size of the screen, None: there is no cover
