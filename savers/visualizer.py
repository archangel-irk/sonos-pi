"""Dancing light, as the players of the nineties had it: Winamp and the first ones of Windows.

    ear.py       hears the wave and the beat
    effects.py   draws them, each effect in its own way
    warp.py      carries on what was drawn before
    here         the scenes take turns, and light becomes colour
"""
import numpy

from savers.ear import Ear
from savers.effects import Kaleidoscope, Smoke, Sparks, Tunnel, Whirl
from savers.options import Color, One, Range
from savers.pixels import SIZE, pack
from savers.warp import X, Y, Canvas, Warp

SCENE = 10         # seconds until the next movement, or the next effect if all take turns
COLOUR = 12        # seconds until the next colour
EVEN = 0.35        # the faster, the fewer lines lie on the same way. So much brighter they are instead
BLEND = 0.3        # the part of them in which one goes over into the other

EFFECTS = {"tunnel": Tunnel, "whirl": Whirl, "kaleidoscope": Kaleidoscope, "smoke": Smoke, "sparks": Sparks}

# From little light to much, at these places. Darkness is black everywhere.
PLACES = 0, 60, 130, 200, 255
COLOURS = {
    "sunset": ((0, 0, 0), (20, 0, 90), (200, 0, 140), (255, 150, 30), (255, 255, 220)),
    "ocean": ((0, 0, 0), (0, 30, 90), (0, 140, 220), (90, 255, 200), (255, 255, 255)),
    "poison": ((0, 0, 0), (0, 60, 20), (60, 200, 0), (240, 240, 40), (255, 255, 230)),
    "lava": ((0, 0, 0), (70, 0, 0), (230, 50, 0), (255, 190, 0), (255, 255, 210)),
    "violet": ((0, 0, 0), (40, 0, 120), (120, 40, 255), (255, 90, 220), (255, 240, 255)),
}


class Visualizer:
    TITLE = "Visualizer"
    OPTIONS = (
        One("effect", "Effect", {"all": "All in turn", **{name: name.capitalize() for name in EFFECTS}}),
        Color("color", "Color", {
            "all": ("All in turn", "conic-gradient(#c8008c, #ff9600, #3cc800, #008cdc, #7828ff, #c8008c)"),
            "sunset": ("Sunset", "#c8008c"), "ocean": ("Ocean", "#008cdc"), "poison": ("Poison", "#3cc800"),
            "lava": ("Lava", "#e63200"), "violet": ("Violet", "#7828ff")}),
        Range("speed", "Speed"),
    )
    FPS = 30

    def __init__(self, effect="all", color="all", speed=100):
        self._speed = speed / 100
        self._scenes = _scenes(effect)
        self._scene = None  # the number of the one that is running
        self._ramps = [_ramp(stops, self._speed ** EVEN) for name, stops in COLOURS.items() if color in ("all", name)]
        self._ear, self._canvas = Ear(), Canvas()

    def go_on_from(self, before):
        self._ear, self._canvas = before._ear, before._canvas

    @staticmethod
    def wants_sound(options):
        return True

    def frame(self, seconds):
        scene = int(seconds / SCENE) % len(self._scenes)
        if scene != self._scene:
            self._begin(scene)
        self._canvas.move(self._warp)
        self._canvas.draw(*self._effect.points(seconds * self._speed, self._ear.listen(seconds)))
        return pack(self._colours(seconds)).take(self._canvas.light).reshape(SIZE, SIZE)

    def _begin(self, scene):
        """What is on the screen stays, only from now on it moves in another way."""
        self._scene = scene
        self._effect, move = self._scenes[scene]
        x, y = move()
        keep = self._effect.KEEP ** self._speed  # so that a trail is equally long at every speed
        self._warp = Warp(X + self._speed * (x - X), Y + self._speed * (y - Y), keep)

    def _colours(self, seconds):
        number, part = divmod(seconds / COLOUR, 1)
        now, then = (self._ramps[int(number + more) % len(self._ramps)] for more in (0, 1))
        return now + (then - now) * max(0, 1 - (1 - part) / BLEND)


def _scenes(name):
    """Pairs of an effect and one of its movements."""
    effects = [EFFECTS[name]()] if name != "all" else [effect() for effect in EFFECTS.values()]
    rounds = max(len(effect.MOVES) for effect in effects)
    return [(effect, effect.MOVES[number % len(effect.MOVES)])
            for number in range(rounds) for effect in effects]


def _ramp(stops, more):
    """The red, green and blue of every light from 0 to 255. With more = 2 it looks twice as bright."""
    light = numpy.arange(256) * more
    return numpy.stack([numpy.interp(light, PLACES, channel) for channel in zip(*stops)], axis=-1)
