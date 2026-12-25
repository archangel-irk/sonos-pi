"""A campfire at night. It is no film: the air is calculated while you watch, and never repeats.

The flames are a small simulation of moving air, on a grid of 85 x 68 cells, one step for a
picture. Hot air rises. Where hot air has cold air beside it, one goes up faster than the other,
and the air between them starts to spin. This spin is all the program keeps of the wind. From the
spin follows the wind everywhere, and the wind carries the heat and the spin along. These few
rules make the tongues that twist, join and tear off. _Air.step is all of it.

The logs, embers and stones are drawn once, by make_fire.py, and lie in fire_pile.npz as layers:
the pile lit by the flames on the left only, in the middle only, on the right only, and by the
embers only. Light adds up, so the picture is the sum of the layers, each as strong as its lamp is
at this moment. That is why the light plays on the bark.

In the end three small numbers describe a pixel: how much light falls on the thing there, how much
the thing glows by itself, and how hot the flame in front of it is. Put side by side they are one
number of 16 bits, and a table that was filled at the start knows the colour for each.
"""
import collections
import itertools
import math
import pathlib

import numpy

from savers.options import One
from savers.pixels import SIZE, pack

PILE = pathlib.Path(__file__).with_name("fire_pile.npz")

# The story of a lively fire, scene by scene, again and again. A steady fire stays in the first one.
#   strength  how strongly it burns, 1 is normal
#   lasts     seconds: the shortest and the longest time
#   slips     the scene begins with a log that slips and throws up sparks
STORY = (
    dict(strength=1, lasts=(15, 35), slips=False),
    dict(strength=1.35, lasts=(5, 8), slips=False),  # it flares up
    dict(strength=1, lasts=(15, 35), slips=False),
    dict(strength=.3, lasts=(8, 10), slips=False),   # it settles to embers
    dict(strength=1.4, lasts=(6, 9), slips=True),
)
KINDLING, SETTLING = .7, 2   # seconds in which it comes two thirds closer to a new strength: up, down
MOOD = .07                   # how much the strength swings within a scene
SIZES = {"small": .7, "medium": 1, "large": 1.25}  # how long a flame lives, and so how high it gets
TALLEST = 1.45               # size times strength. With more the tips would all end at the top of the grid

FALL = .3                    # seconds until a slipping log lands
RETURN = 45                  # seconds in which it creeps back to its old place, too slowly to be seen

TEMPO = .8                   # 1 is the speed of a real fire; a slower one looks larger and calmer

# The grid of the air. All speeds below are in cells a second.
CELL = 2                     # pixels
ROWS, COLUMNS = 85, 68
TOP = 12                     # pixels above the grid
LEFT = SIZE // 2 - COLUMNS + 1
# Rows and columns of the picture that the grid covers.
FLAMES = slice(TOP, TOP + (ROWS - 1) * CELL), slice(LEFT, LEFT + (COLUMNS - 1) * CELL)
ROOT, SAG = 81, 4            # the row where the flames start: in the middle, and how much lower at the sides
WIDTH = 29                   # cells from the middle to the last flame on each side
TAPER = .5                   # how much weaker the last flame is than the one in the middle

# The flames.
RISE = 78, 168               # speed of the air at the logs and at the top: faster makes longer tongues
GATHER = 1                   # how strongly the rising air draws in the air beside it: more makes a pointed fire
COOLING = 1.7                # heat lost in a second. A flame starts with HOTTEST at most and is gone at 0
POINTED = 3                  # how much sooner a flame dies high up, and most of all high up at the sides
PULL = 2800                  # how strongly heat makes the air spin at the logs: more is wilder
CALMING = 3.5                # how fast the spin dies away: with less the flames grow mushroom heads
LARGEST_SWIRL = .3           # more leaves only smaller swirls
WAVES = 30                   # kinds of swirls. More would add finer ones, take longer and make the edges restless
SWAY = 12                    # speed of the wind that leans the fire to the left and to the right
SHARPNESS = .6               # 0 is soft

# How hot the logs burn along their length: the sum of three rows of random numbers, coarse, finer
# and finest.
KNOTS = 6, 15, 31            # numbers in a row, from the left end of the grid to the right end
PACES = 1, 1.6, 2.5          # new rows a second
PARTS = .8, 1.3, 2.1         # how much each row counts: more makes hotter flames and larger gaps
FUEL = .6                    # heat of an average place
HOTTEST = 1.25               # the most a place can get

# There is a second flame, nearer to the eye. It costs almost nothing, because it is the first one
# as it was a moment ago, in a mirror. Where the two overlap, the fire is brighter.
ECHO = 23                    # pictures ago
NEARER = 4                   # cells lower
FAR, NEAR = .65, .45         # how bright the two are

SPARKS = 5                   # new ones a second
SHEAF = 600                  # new ones a second just when a log lands. A second later there are few
MOST_SPARKS = 140            # at the same time
GRAVITY = 110                # pixels a second, each second: heavy sparks fall back in an arc

# The light on the logs.
SOFTLY = .4                  # seconds: it follows the flames with this delay. Without it the light would tremble
FROM_FLAMES, FROM_EMBERS = 1.35, .9  # how bright it is

# The colours of a flame, of glowing coal, and of wood in the light: from nothing (0) to the most (1).
# Dark colours are pure red. A dark brown would look like grey fog on a panel with a lamp behind it.
FLAME = ((0, (0, 0, 0)), (.04, (24, 0, 0)), (.1, (130, 12, 0)), (.17, (232, 58, 0)), (.25, (255, 106, 3)),
         (.35, (255, 152, 16)), (.48, (255, 198, 52)), (.65, (255, 232, 125)), (.85, (255, 250, 205)),
         (1, (255, 252, 230)))
GLOW = (0, (0, 0, 0)), (.25, (110, 10, 0)), (.5, (230, 50, 2)), (.75, (255, 125, 18)), (1, (255, 215, 100))
LIGHT = ((0, (0, 0, 0)), (.1, (14, 0, 0)), (.25, (68, 16, 0)), (.5, (160, 58, 9)), (.75, (232, 122, 36)),
         (1, (255, 195, 100)))
HEATS, GLOWS, LIGHTS = 64, 32, 32    # the steps of each: 6, 5 and 5 bits


class Fire:
    TITLE = "Campfire"
    OPTIONS = (
        One("life", "Life of the fire", {"lively": "Flares up and settles", "steady": "Burns evenly"}),
        One("size", "Flames", {"small": "Small", "medium": "Medium", "large": "Large"}, "medium"),
    )
    FPS = 30

    def __init__(self, life="lively", size="medium", seed=None):
        """seed: any number, for a test. Two fires with the same seed burn alike."""
        chance = numpy.random.default_rng(seed)
        self._story = _Story(chance, STORY if life == "lively" else STORY[:1])
        self._air = _Air(chance, SIZES[size])
        for _ in range(60):  # the fire already burns when the screen lights up
            self._air.step(TEMPO / self.FPS, self._story.strength)
        self._pile = _Pile(self._air.light(), self._story)
        self._sparks = _Sparks(chance)
        self._colours = _colours()
        self._last = 0

    def frame(self, seconds):
        # After a pause the fire simply goes on where it was.
        passed = min(max(seconds - self._last, 0), 1 / 15)
        self._last = seconds
        self._story.step(passed)
        self._air.step(passed * TEMPO, self._story.strength)
        self._sparks.step(passed * TEMPO, self._air, self._story)

        picture = self._pile.draw(passed, self._air.light(), self._story)
        self._draw_flames(picture)
        self._sparks.draw(picture)
        return self._colours.take(picture)

    def _draw_flames(self, picture):
        far, near = self._air.flames()
        # Above the pile nothing hides a flame, so there the two are added while they are still small.
        split = (self._pile.top - TOP) // CELL
        above = _double((far + near)[:split + 1])
        below = _double(far[split:]) * self._pile.shows_far + _double(near[split:]) * self._pile.shows_near

        heat = numpy.concatenate((above, below))
        heat += self._pile.grain[FLAMES]
        numpy.minimum(heat, HEATS - 1, out=heat)
        picture[FLAMES] += heat.astype(numpy.uint16) * (GLOWS * LIGHTS)  # into the upper bits


class _Story:
    """What happens in the long run: how strong the fire is, and when the log slips."""

    def __init__(self, chance, scenes):
        self._chance = chance
        self._scenes = itertools.cycle(scenes)
        self._time = 0
        self.strength = 1    # of the fire
        self.slip = 0        # where the log is: 0 is its old place, 1 where it falls to
        self.since_fall = math.inf  # seconds since it has landed
        self._next_scene()

    def _next_scene(self):
        scene = next(self._scenes)
        self._wanted = scene["strength"]
        self._left = self._chance.uniform(*scene["lasts"])  # seconds
        self._falling = scene["slips"]

    def step(self, passed):
        self._time += passed
        self._left -= passed
        if self._left < 0:
            self._next_scene()
        self._change_strength(passed)
        self._move_log(passed)

    def _change_strength(self, passed):
        # The lengths of these two waves do not fit into each other, so nobody notices a rhythm.
        mood = math.sin(.9 * self._time) + math.sin(.37 * self._time)
        missing = self._wanted + MOOD * mood - self.strength
        self.strength += missing * passed / (KINDLING if missing > 0 else SETTLING)

    def _move_log(self, passed):
        self.since_fall += passed
        if self._falling:
            # What falls gets faster and faster.
            self.slip = min(self.slip + (.3 + 2 * self.slip) * passed / FALL, 1)
            if self.slip == 1:
                self._falling, self.since_fall = False, 0
        else:
            self.slip = max(self.slip - passed / RETURN, 0)


class _Air:
    """The simulation: the heat, the spin, and the wind that follows from the spin."""

    def __init__(self, chance, size):
        self._y, self._x = numpy.mgrid[0:ROWS, 0:COLUMNS].astype(numpy.float32)
        self._heat, self._spin, self._up, self._sideways = numpy.zeros((4, ROWS, COLUMNS), numpy.float32)
        self._shown = collections.deque(maxlen=ECHO + 1)  # the last pictures, the newest at the end
        self._time = 0
        self._ribbons = [_Ribbon(chance, knots) for knots in KNOTS]

        self._aside = self._x - (COLUMNS - 1) / 2
        self._out = abs(self._aside) / WIDTH  # 0 in the middle, 1 at the last flame on each side
        self._root = ROOT + SAG * self._out
        self._height = numpy.clip((self._root - self._y) / ROOT, 0, 1)  # 0 at the logs, 1 at the top
        self._fuel = self._where_it_burns()
        self._size = size
        self._cooling = self._how_it_cools()
        self._inside = self._where_the_grid_ends()

        self._rise = RISE[0] + (RISE[1] - RISE[0]) * self._height
        # Air that gets faster on its way up draws in more air from the sides.
        self._gather = -GATHER * self._aside * (RISE[1] - RISE[0]) / ROOT * (self._height > 0)
        # Low down the tongues are bent, further up they are only drawn out: that makes the pointed tips.
        self._pull = PULL * (1 - self._height[:, 1:-1])
        self._waves_y, curved_y = _waves(ROWS)
        self._waves_x, curved_x = _waves(COLUMNS)
        self._to_stream = (1 / (curved_y[:, None] + curved_x + LARGEST_SWIRL ** 2)).astype(numpy.float32)

    def _where_it_burns(self):
        """The wood burns along the row `root`, best in the middle: there are the highest flames."""
        along = numpy.clip(4 - 4 * self._out, 0, 1) * (1 - TAPER * self._out ** 2)
        return along * numpy.exp(-((self._y - self._root) / 2.5) ** 2)

    def _how_it_cools(self):
        """Heat lost in a second. The higher, the more: so the fire ends in points of different height.
        With the same loss everywhere a strong fire would run against the end of the grid."""
        return COOLING * (1 + POINTED * self._height ** 3 * (.5 + 2 * self._out ** 2))

    def _where_the_grid_ends(self):
        """1, and near the edges less and less down to 0: there the wind calms down and flames go out."""
        sides = numpy.minimum(self._x, COLUMNS - 1 - self._x) / 5
        above, below = self._y / 9, (ROWS - 1 - self._y) / 2
        return numpy.minimum(sides, numpy.minimum(above, below)).clip(0, 1)

    def step(self, passed, strength):
        self._time += passed
        self._find_wind()
        self._heat, self._spin = self._carry((self._heat, self._spin), passed)
        self._heat *= self._inside
        self._heat -= self._cooling * (passed / min(self._size * strength, TALLEST))
        numpy.maximum(self._heat, self._fuel * self._burning(strength), out=self._heat)
        # Heat with less heat beside it starts to spin, and all spin dies away.
        self._spin *= self._inside * (1 - CALMING * passed)
        hotter_to_the_right = (self._heat[:, 2:] - self._heat[:, :-2]) / 2
        self._spin[:, 1:-1] -= hotter_to_the_right * self._pull * passed

        self._shown.append(_sharpened(self._heat) * (HEATS - 1))

    def _find_wind(self):
        """From the spin to the wind.

        There is a landscape, called the stream function, with the wind blowing along its contour
        lines, and the spin at a place is how much the landscape is curved there. So the curvature
        is known and the height is wanted. For any landscape that is hard, but for one regular wave
        it is a division: a wave with half the length is curved four times as much. So the spin is
        taken apart into waves, each is divided, and they are added up again. Both ways are only
        multiplications of matrices (@), and in those the computer is quicker than in anything else.
        """
        waves = self._waves_y @ self._spin @ self._waves_x.T
        stream = self._waves_y.T @ (waves * self._to_stream) @ self._waves_x
        lean = SWAY * (math.sin(.7 * self._time) + math.sin(.31 * self._time)) / 2
        self._up = self._rise.copy()
        self._up[:, 1:-1] += (stream[:, 2:] - stream[:, :-2]) / 2
        self._sideways = self._gather + self._height * lean
        self._sideways[1:-1] += (stream[2:] - stream[:-2]) / 2

    def _carry(self, fields, passed):
        """Move what is in the air with the wind.

        It is done backwards: each cell asks where its air was a moment ago, and takes what was
        there. That place lies between four cells, so it is a mixture of the four.
        """
        y = (self._y + self._up * passed).clip(0, ROWS - 1.001)
        x = (self._x - self._sideways * passed).clip(0, COLUMNS - 1.001)
        row, column = numpy.floor(y), numpy.floor(x)
        cell = (row * COLUMNS + column).astype(numpy.intp)
        down, right = y - row, x - column
        both = down * right
        below, beside, here = down - both, right - both, 1 - down - right + both
        carried = []
        for field in fields:
            flat = field.reshape(-1)  # flat[1:] is the same field, seen from the cell on the right
            carried.append(flat.take(cell) * here + flat[1:].take(cell) * beside
                           + flat[COLUMNS:].take(cell) * below + flat[COLUMNS + 1:].take(cell) * both)
        return carried

    def _burning(self, strength):
        """How hot the wood burns in each column. In many it does not: that leaves gaps in the fire."""
        wood = sum(ribbon.at(self._time * pace) * part
                   for ribbon, pace, part in zip(self._ribbons, PACES, PARTS))
        # Less the average: where one place burns less another one burns more, and the fire never goes out.
        return (wood - wood.mean() + FUEL * (.5 + .5 * strength)).clip(0, HOTTEST)

    def wind_at(self, place):
        """The wind at places of the picture, up and to the right, in pixels a second."""
        in_grid = ((place - [[TOP], [LEFT]]) / CELL).clip(0, [[ROWS - 1], [COLUMNS - 1]])
        row, column = in_grid.astype(numpy.intp)
        cell = row * COLUMNS + column
        return self._up.take(cell) * CELL, self._sideways.take(cell) * CELL

    def flames(self):
        """The heat of the two flames, the far one and the near one, 0 to HEATS and sometimes more."""
        far = self._shown[-1] * FAR
        near = numpy.zeros_like(far)
        near[NEARER:] = self._shown[0][:-NEARER, ::-1] * NEAR
        return far, near

    def light(self):
        """How bright the left, the middle and the right third of the fire are, around 0 to 2."""
        columns, third = self._heat.sum(axis=0), COLUMNS // 3
        thirds = columns[:third].sum(), columns[third:-third].sum(), columns[-third:].sum()
        light = 36 * numpy.array(thirds) / self._heat.size
        return light / (1 + .3 * light)  # the eye gets used to a bright light


class _Ribbon:
    """A row of random numbers that slowly turns into the next row, and so on."""

    def __init__(self, chance, knots):
        x = numpy.linspace(0, knots - 1, COLUMNS)
        rows = [numpy.interp(x, range(knots), row) for row in chance.random((256, knots))]
        self._rows = numpy.stack(rows).astype(numpy.float32)

    def at(self, moment):
        number = int(moment)
        part = moment - number
        part = part * part * (3 - 2 * part)  # softly out of one row and into the next
        return self._rows[number % 256] * (1 - part) + self._rows[(number + 1) % 256] * part


class _Pile:
    """The logs, embers and stones."""

    def __init__(self, lamps, story):
        """lamps: how bright the fire is on the left, in the middle and on the right."""
        with numpy.load(PILE) as file:
            lit, glow, shows = (file[name] / numpy.float32(255) for name in ("lit", "glow", "shows"))
            self.top, left = map(int, file["corner"])
            tile = file["grain"] / numpy.float32(256)
        # A fixed, irregular noise from 0 to 1. Added before the numbers are rounded, it turns the bands
        # that few steps would show into a soft change. Where nothing is lit it is rounded away: black.
        self.grain = numpy.tile(tile, (4, 4))[:SIZE, :SIZE]
        self._shape = rows, columns = lit.shape[2:]
        self._area = slice(self.top, self.top + rows), slice(left, left + columns)  # of the picture

        # The layers for every position of the log that slips...
        flames = slice(FLAMES[0].stop - self.top), slice(LEFT - left, FLAMES[1].stop - left)
        self._all = [self._with_grain(lit, LIGHTS), self._with_grain(glow, GLOWS), shows[:, :, *flames]]
        self._positions = len(lit)
        # ... and for the present one.
        self._slip = None
        self._move_log(0)

        self._time = 0
        self._lamps = lamps
        self._light = self._draw_light()
        self._glow = self._draw_glow(story)
        self._turn = 0

    def _with_grain(self, layers, steps):
        """Make the grain one more layer: that way it costs almost nothing. Each layer becomes one long row."""
        positions, count, rows, columns = layers.shape
        grain = numpy.broadcast_to(self.grain[self._area], (positions, 1, rows, columns))
        return numpy.concatenate((layers * (steps - 1), grain), axis=1).reshape(positions, count + 1, -1)

    def draw(self, passed, lamps, story):
        """The picture without flames: the light in the lowest 5 bits, the glow in the next 5."""
        self._time += passed
        self._lamps = self._lamps + (lamps - self._lamps) * min(passed / SOFTLY, 1)
        self._move_log(story.slip)
        # Light and glow change slowly, so they take turns: each is new in every second picture.
        self._turn = 1 - self._turn
        if self._turn:
            self._light = self._draw_light()
        else:
            self._glow = self._draw_glow(story)
        picture = numpy.zeros((SIZE, SIZE), numpy.uint16)  # black, that is the night
        picture[self._area] = (self._light + self._glow * LIGHTS).reshape(self._shape)
        return picture

    def _draw_light(self):
        return _mixed((*(FROM_FLAMES * self._lamps), FROM_EMBERS, 1), self._lit_layers, LIGHTS)

    def _draw_glow(self, story):
        # Without high flames the eye gets used to the dark, and the embers look brighter.
        strength = 1.35 - .35 * min(story.strength, 1)
        # When the log lands they flare up, within a quarter of a second.
        strength += .5 * min(4 * story.since_fall, 1) * math.exp(-story.since_fall / 2)
        # They breathe in three parts, each in its own time.
        breath = [strength + .3 * math.sin(speed * self._time) for speed in (1.1, 1.37, .83)]
        return _mixed((*breath, 1), self._glow_layers, GLOWS)

    def _move_log(self, slip):
        """Get the layers for the place of the log. Mostly it is where it was for the last picture."""
        slip = round(slip, 2)
        if slip == self._slip:
            return
        self._slip = slip
        # The stored positions are about a pixel apart. A mixture of two looks like a place between them.
        position = slip * (self._positions - 1)
        before = min(int(position), self._positions - 2)
        part = numpy.float32(position - before)
        self._lit_layers, self._glow_layers, shows = (
            layers[before] * (1 - part) + layers[before + 1] * part for layers in self._all)
        # How much of the far and of the near flame the logs leave to see, 0 to 1.
        self.shows_far, self.shows_near = shows


def _mixed(strengths, layers, steps):
    """The sum of the layers, each multiplied by its strength, as whole numbers below `steps`."""
    level = numpy.array(strengths, numpy.float32) @ layers
    numpy.minimum(level, steps - 1, out=level)
    return level.astype(numpy.uint16)


class _Sparks:
    """A fixed number of sparks. One that has died waits until it is thrown again."""

    def __init__(self, chance):
        self._chance = chance
        # In all pairs y comes first, then x, as in a picture. Pixels, and pixels a second.
        self._place, self._speed = numpy.zeros((2, 2, MOST_SPARKS), numpy.float32)
        self._age, self._life = numpy.zeros((2, MOST_SPARKS), numpy.float32)  # seconds
        # Most are small, few are large. A small one is light: the wind takes it along at once.
        self._size = chance.random(MOST_SPARKS, numpy.float32) ** 2
        self._drag = 6 - 4.5 * self._size
        # Each is drawn as a few dots, at the places where it was in the last moment: a short streak.
        self._before = numpy.linspace(0, .022, 5, dtype=numpy.float32)[:, None]  # seconds
        self._around = numpy.mgrid[-1:2, -1:2].reshape(2, -1, 1, 1).astype(numpy.float32)

    def step(self, passed, air, story):
        self._age += passed
        wild = math.exp(-3 * story.since_fall)  # 1 when the log lands, nearly 0 a second later
        self._throw(self._chance.poisson((SPARKS * story.strength + SHEAF * wild) * passed), wild)
        up, sideways = air.wind_at(self._place)
        up = up * (.65 * numpy.exp(-.9 * self._age))  # the hot air soon leaves a spark behind
        follow = numpy.minimum(self._drag * passed, 1)
        self._speed[0] += (-up - self._speed[0]) * follow + GRAVITY * passed
        self._speed[1] += (.7 * sideways - self._speed[1]) * follow + self._chance.normal(0, 14, MOST_SPARKS)
        self._place += self._speed * passed

    def _throw(self, count, wild):
        """wild: 0 for sparks that rise by themselves, 1 for those that a falling log knocks out."""
        if not count:
            return
        free = numpy.flatnonzero(self._age >= self._life)[:count]
        chance, count = self._chance, len(free)
        self._place[:, free] = chance.uniform(140, 175, count), chance.normal(118, 16, count)
        self._speed[0, free] = chance.uniform(-120 - 260 * wild, -40, count)
        self._speed[1, free] = chance.normal(0, 25 + 65 * wild, count)
        self._age[free], self._life[free] = 0, chance.uniform(.6, 2.2 + wild, count)

    def draw(self, picture):
        alive = numpy.flatnonzero(self._age < self._life)
        dots = self._place[:, None, alive] - self._speed[:, None, alive] * self._before
        pixels = numpy.floor(dots)[:, None] + self._around  # the 9 pixels around each dot
        down, right = pixels + .5 - dots[:, None]           # and how far they are from it

        fresh = 1 - self._age[alive] / self._life[alive]
        hottest = (.1 + (.25 + .55 * self._size[alive]) * fresh) * (HEATS - 1)
        radius = 1 + .6 * self._size[alive]
        heat = hottest * (1 - (down * down + right * right) / radius ** 2)

        row, column = pixels
        seen = (heat > 0) & (row >= 0) & (row < SIZE) & (column >= 0) & (column < SIZE)
        number = (row[seen] * SIZE + column[seen]).astype(numpy.intp)
        colours = picture.reshape(-1)
        # Behind a spark the thing stays as it is: only the heat in the upper bits is new. The larger
        # number is the hotter one, so of a spark and a flame the hotter one is seen.
        thing = colours[number] % (GLOWS * LIGHTS)
        numpy.maximum.at(colours, number, heat[seen].astype(numpy.uint16) * (GLOWS * LIGHTS) + thing)


def _sharpened(heat):
    """Make a cell brighter when it is hotter than its neighbours, and darker when it is colder. Only
    from left to right: upwards the tongues shall stay soft."""
    sharp = numpy.zeros_like(heat)
    beside = heat[:, :-2] + heat[:, 2:]
    numpy.maximum(heat[:, 1:-1] * (1 + SHARPNESS) - beside * (SHARPNESS / 2), 0, out=sharp[:, 1:-1])
    return sharp


def _double(small):
    """Twice as large and smooth. Each new pixel is 3/4 of the nearest old one and 1/4 of the next."""
    near, far = small * .75, small * .25
    wide = numpy.empty((small.shape[0], small.shape[1] * 2 - 2), numpy.float32)
    numpy.add(near[:, :-1], far[:, 1:], out=wide[:, 0::2])
    numpy.add(far[:, :-1], near[:, 1:], out=wide[:, 1::2])
    near, far = wide * .75, wide * .25
    large = numpy.empty((small.shape[0] * 2 - 2, wide.shape[1]), numpy.float32)
    numpy.add(near[:-1], far[1:], out=large[0::2])
    numpy.add(far[:-1], near[1:], out=large[1::2])
    return large


def _waves(length):
    """Waves that are 0 at both ends of the grid: half a wave, a whole one, one and a half... and for
    each how much it is curved for its height."""
    number = numpy.arange(1, WAVES + 1)
    angle = math.pi / (length + 1)
    waves = math.sqrt(2 / (length + 1)) * numpy.sin(angle * numpy.outer(number, range(1, length + 1)))
    return waves.astype(numpy.float32), 2 - 2 * numpy.cos(angle * number)


def _colours():
    """The colour for each of the 65536 mixtures of heat, glow and light."""
    heat, glow, light = _ramp(FLAME, HEATS), _ramp(GLOW, GLOWS), _ramp(LIGHT, LIGHTS)
    thing = numpy.minimum(glow[:, None] + light, 255)
    # A flame shines on top of what is behind it, like two projectors on one wall. The brighter the
    # one is, the less the other can add: a plain sum would turn orange into lemon yellow.
    flame = heat[:, None, None]
    return pack(flame + thing * (1 - flame / 255)).reshape(-1)


def _ramp(stops, steps):
    """`steps` colours that flow from stop to stop, as (red, green, blue)."""
    places = [place for place, colour in stops]
    amount = numpy.linspace(0, 1, steps)
    channels = [numpy.interp(amount, places, [colour[i] for place, colour in stops]) for i in range(3)]
    return numpy.stack(channels, axis=-1)
