"""Draw the logs, embers and stones of the campfire, once: writes fire_pile.npz for fire.py.

    python3 -m savers.make_fire                 about a minute
    python3 -m savers.make_fire look.png        only one picture, to look at after a change below

The scene is not made of triangles but of distances: each thing can tell, for any point in space,
how far away its surface is. To find out what a pixel shows, a ray starts at the eye and walks into
the scene. The distance tells how far it can go in one step without running into anything. When the
distance is almost zero, the ray has arrived. This is called ray marching.

The fire flickers, so the light cannot be painted into the picture. Instead the scene is lit by one
lamp after the other, each picture is stored, and fire.py adds them up, each as bright as its lamp
is at that moment. The same is done with the glow of the embers, in three parts, so that they can
breathe one after the other. All of this is stored for each position of the log that slips.

The file also holds a square of evenly scattered numbers, see _blue_noise.

Space: x to the right, y up, z towards the eye, in pixels; the middle of the fire is 0, 0, 0.
"""
import multiprocessing
import pathlib
import sys

import numpy
from PIL import Image

from savers.pixels import SIZE

PILE = pathlib.Path(__file__).with_name("fire_pile.npz")

POSES = 14               # positions of the slipping log
TOP, BOTTOM = 108, 232   # the rows of the picture that have anything of the pile in them
LEFT, RIGHT = 20, 220    # and the columns
GROUND = 192             # the row of the point 0, 0, 0
TILT = 17                # degrees: how far the eye looks down
FINER = 2                # rays for a pixel, in each direction

TO_EYE = numpy.array([0, numpy.sin(numpy.radians(TILT)), numpy.cos(numpy.radians(TILT))], numpy.float32)
UP = numpy.array([0, TO_EYE[2], -TO_EYE[1]], numpy.float32)

# A lamp is the average of a few points, that makes soft shadows. The flames burn at these places:
LAMPS = {
    "left": [(-34, 46, 22), (-24, 72, 6), (-44, 34, -4), (-20, 30, 30)],
    "middle": [(0, 60, 24), (4, 96, 4), (-6, 120, -4), (6, 44, 34)],
    "right": [(34, 46, 24), (24, 74, 6), (44, 34, -4), (20, 34, 34)],
    "embers": [(-22, 9, 44), (16, 9, 46), (0, 12, 20), (32, 8, 30)],
}
# A little light from the side of the eye, or the front of everything would be black.
NIGHT, NIGHT_LIGHT = [(-110, 90, 260), (110, 90, 260)], .32

# The flames burn in two planes, see fire.py. What is nearer to the eye than its plane hides the flame.
FAR_FLAMES, NEAR_FLAMES = -6, 14   # z


# ---- patterns ----
# Squares of 256 x 256 numbers that repeat without a seam. Bark, cracks and dirt are made of them.

PATTERN = 256


def _noise(seed, rows, columns, octaves, gain=.5):
    """Soft random hills between about -1 and 1, with smaller and smaller hills on top of them."""
    chance, hills, height = numpy.random.default_rng(seed), 0, 1
    for _ in range(octaves):
        knots = chance.uniform(-1, 1, (rows, columns))
        hills = hills + height * _spread(_spread(knots).T).T
        rows, columns, height = rows * 2, columns * 2, height * gain
    return hills.astype(numpy.float32)


def _spread(knots):
    """Fill the space between the rows of `knots` smoothly."""
    place = numpy.arange(PATTERN) / PATTERN * len(knots)
    row = place.astype(int)
    part = _smooth(0, 1, place - row)[:, None]
    return knots[row] * (1 - part) + knots[(row + 1) % len(knots)] * part


def _cells(seed, rows, columns, disorder):
    """Irregular tiles, like dried mud. Return the distance to the next crack and a number for each tile."""
    chance = numpy.random.default_rng(seed)
    centre_y = numpy.arange(rows)[:, None] + .5 + chance.uniform(-.5, .5, (rows, columns)) * disorder
    centre_x = numpy.arange(columns) + .5 + numpy.arange(rows)[:, None] % 2 / 2
    centre_x = centre_x + chance.uniform(-.5, .5, (rows, columns)) * disorder
    number = chance.random((rows, columns))

    y, x = numpy.mgrid[0:PATTERN, 0:PATTERN] / PATTERN * numpy.array([rows, columns])[:, None, None]
    first, second = numpy.full((2, PATTERN, PATTERN), 9.)   # distances to the two nearest centres
    tile = numpy.zeros((PATTERN, PATTERN))
    for down in range(-2, 3):
        for right in range(-2, 3):
            row, column = y.astype(int) + down, x.astype(int) + right
            inside = row % rows, column % columns
            away = numpy.hypot(centre_y[inside] + row - inside[0] - y,
                               centre_x[inside] + column - inside[1] - x)
            nearer = away < first
            second = numpy.where(nearer, first, numpy.minimum(second, away))
            tile = numpy.where(nearer, number[inside], tile)
            first = numpy.minimum(first, away)
    return (second - first).astype(numpy.float32), tile.astype(numpy.float32)


def _smooth(start, end, value):
    """0 before `start`, 1 after `end`, a soft S between them. `start` may be the larger one."""
    part = numpy.clip((value - start) / (end - start), 0, 1)
    return part * part * (3 - 2 * part)


def _read(pattern, y, x):
    """The pattern at any place. y and x count whole patterns: 1.25 is a quarter into the second one."""
    y, x = numpy.broadcast_arrays(numpy.asarray(y % 1) * PATTERN, numpy.asarray(x % 1) * PATTERN)
    row, column = y.astype(numpy.intp), x.astype(numpy.intp)
    down, right = (y - row).astype(numpy.float32), (x - column).astype(numpy.float32)
    # The place lies between four numbers: mix them. After the last row comes the first one again.
    row, next_row = row % PATTERN * PATTERN, (row + 1) % PATTERN * PATTERN
    column, next_column = column % PATTERN, (column + 1) % PATTERN
    above = pattern.take(row + column) * (1 - right) + pattern.take(row + next_column) * right
    below = pattern.take(next_row + column) * (1 - right) + pattern.take(next_row + next_column) * right
    return above * (1 - down) + below * down


# On a log the rows of a pattern run along the log, the columns run around it.
RIDGES = 1 - 1.6 * abs(_noise(1, 3, 9, 4))        # bark
GRAIN = _noise(7, 8, 32, 3)
CRACKS, BLOCKS = _cells(5, 30, 16, .6)            # charred wood breaks into small blocks
FISSURES = abs(_noise(31, 5, 8, 3))               # and has long deep cracks
HEAT = _noise(33, 5, 5, 3, .55)
COALS, COAL = _cells(21, 21, 21, .9)
ROUGH = _noise(9, 3, 3, 3)
FINE = _noise(11, 32, 32, 3)


# ---- things ----
# Each has `distance(points)` and `look(points)`: how much light the surface gives back, how much it glows.

class Log:
    def __init__(self, start, end, radius, seed, burnt, bend=2, hot=0, turned=0):
        """burnt: distances from the middle of the fire. Nearer than the first one it is all coal,
        further than the second one it is still bark. hot: more or less glow than usual."""
        self.start, self.end = numpy.array(start, numpy.float32), numpy.array(end, numpy.float32)
        self.radius, self.seed, self.burnt, self.bend = radius, seed, burnt, bend
        self.hot, self.turned = hot, turned
        self.length = float(numpy.linalg.norm(self.end - self.start))
        self.axis = (self.end - self.start) / self.length
        self.side = numpy.cross(self.axis, [0, 1, 0]).astype(numpy.float32)
        self.side /= numpy.linalg.norm(self.side)
        self.top = numpy.cross(self.side, self.axis)
        # Where in the patterns this log begins, so that no two logs have the same bark.
        self.shift = numpy.random.default_rng(seed).random(4).astype(numpy.float32)

    def distance(self, points):
        along, away, around = self._place(points)
        coal = self._coal(points, along)
        surface = self.radius + 1.2 * _read(ROUGH, along / 160 + self.shift[1], around)
        surface = surface + self._relief(along, around, coal)
        beyond_the_end = numpy.maximum(-along, along - self.length) + .1 * _read(FINE, away / 60, around)
        return numpy.maximum(away - surface, beyond_the_end)

    def _place(self, points):
        """How far along the log a point is, how far from its axis, where around it (1 is a full turn)."""
        points = points - self.start
        along = points @ self.axis
        bow = along / self.length * numpy.pi
        side = points @ self.side - .6 * self.bend * numpy.sin(2 * bow + self.seed)
        top = points @ self.top - self.bend * numpy.sin(bow)
        return along, numpy.hypot(side, top), numpy.arctan2(top, side) / (2 * numpy.pi) + self.turned

    def _coal(self, points, along):
        """1 where the wood is burnt to coal, 0 where it still has bark."""
        x, y, z = points.T
        from_fire = numpy.hypot(numpy.hypot(x, z * 1.2), (y - 20) * .8)
        edge = 9 * _read(ROUGH, x / 90 + self.shift[0], y / 90 + z / 70)
        inner_end = _smooth(self.length - 30, self.length - 8, along + edge)
        return numpy.maximum(_smooth(self.burnt[1] + 14, self.burnt[0] + 8, from_fire + edge), inner_end)

    def _patterns(self, along, around):
        ridges = _read(RIDGES, along / 128 + self.shift[0], around + self.shift[1])
        cracks = _read(CRACKS, along / 150 + self.shift[2], around + self.shift[3])
        fissures = _read(FISSURES, along / 150 + self.shift[0], around + self.shift[2])
        return ridges, cracks, fissures

    def _relief(self, along, around, coal):
        ridges, cracks, fissures = self._patterns(along, around)
        charred = .9 * _smooth(0, .35, cracks) + 1.4 * _smooth(0, .09, fissures) - 2.5
        return 2.4 * (ridges - .6) * (1 - coal) + charred * coal

    def look(self, points):
        along, away, around = self._place(points)
        coal = self._coal(points, along)
        ridges, cracks, fissures = self._patterns(along, around)
        block = _read(BLOCKS, along / 150 + self.shift[2], around + self.shift[3])
        cut = numpy.maximum(-along, along - self.length) > -.7

        grain = 1 + .35 * _read(GRAIN, along / 128 + self.shift[2], around)
        bark = .42 * (.35 + .75 * numpy.clip(ridges, 0, 1)) * grain
        colour = bark * (1 - coal) + (.1 + .1 * block) * coal
        colour = numpy.where(cut, self._rings(away, around) * (1 - .9 * _smooth(.2, .7, coal)), colour)

        # The coal glows in its cracks, in some places more than in others, and most on the lower side.
        below = _smooth(-.7, .6, numpy.sin(2 * numpy.pi * (around - self.turned - .5)))
        patches = 1.2 * _read(HEAT, along / 130 + self.shift[1], around + self.shift[0])
        heat = _smooth(0, .8, patches + .85 * below + self.hot) * _smooth(.45, 1, coal)
        lines = numpy.maximum(.62 * _smooth(.3, .02, cracks), _smooth(.085, 0, fissures))
        glow = lines * heat + .34 * heat ** 3 * (.4 + .9 * block)
        glowing_end = .16 * _smooth(.5, 1, coal) * numpy.clip(1 + 1.5 * _read(HEAT, away / 40, around), 0, 2)
        return colour, numpy.where(cut, glowing_end, glow)

    def _rings(self, away, around):
        """The cut end: pale wood with year rings, and dark bark around it."""
        ring = .5 + .5 * numpy.cos(2 * numpy.pi * (away / 3.8 + .3 * _read(ROUGH, around, .3)))
        wood = 3 * (.55 + .45 * ring)
        return wood + (.35 - wood) * _smooth(.72 * self.radius, .86 * self.radius, away)


class Stone:
    def __init__(self, middle, size, seed):
        self.middle, self.size = numpy.array(middle, numpy.float32), numpy.array(size, numpy.float32)
        self.shift = numpy.random.default_rng(seed).random(4).astype(numpy.float32)

    def distance(self, points):
        x, y, z = ((points - self.middle) / self.size).T
        dents = .3 * _read(ROUGH, x * .3 + self.shift[0], y * .3 + z * .25 + self.shift[1])
        rough = .06 * _read(FINE, x * .2 + self.shift[2], (y + z) * .2 + self.shift[3])
        return (numpy.sqrt(x * x + y * y + z * z) - 1 + dents + rough) * self.size.min()

    def look(self, points):
        x, y, z = points.T
        spots = .15 * _read(FINE, x / 50 + z / 70, y / 50) + .3 * _read(ROUGH, x / 60, (y + z) / 60)
        return .95 * (.7 + 1.5 * spots), numpy.zeros(len(points), numpy.float32)


class Ground:
    """Earth, and a flat heap of coals in the middle."""

    def distance(self, points):
        x, y, z = points.T
        gap, number = self._coals(x, z)
        heap = self._heap(x, z)
        height = 8 * _smooth(80, 10, numpy.hypot(x * .9, (z - 22) * 1.15))
        height = height + heap * numpy.sqrt(_smooth(-.05, .75, gap)) * (2 + 7 * number)
        height = height + .5 * _read(FINE, x / 90, z / 90) * (1 - heap / 2)
        return (y - height) * .75    # on a slope the ground is nearer than straight down

    def _coals(self, x, z):
        return _read(COALS, z / 170 + .3, x / 170 + .1), _read(COAL, z / 170 + .3, x / 170 + .1)

    def _heap(self, x, z):
        edge = 16 * _read(ROUGH, x / 150, z / 150)
        return _smooth(84, 50, numpy.hypot(x * .9, (z - 22) * 1.15) + edge)

    def look(self, points):
        x, _, z = points.T
        gap, number = self._coals(x, z)
        heap = self._heap(x, z)
        earth = .17 + .08 * _read(FINE, x / 40, z / 40)
        colour = earth * (1 - heap) + (.1 + .22 * number) * heap
        colour = colour * _smooth(125, 60, numpy.hypot(x, z - 10))   # further away it is night

        patches = _read(ROUGH, x / 75 + .2, z / 60 + .6)
        heat = _smooth(80, 26, numpy.hypot(x * .95, (z - 22) * 1.25) - 26 * patches)
        heat = heat * (.55 + .45 * _smooth(-.5, .4, patches))
        # The gaps between the coals glow, and some of the coals.
        glow = .8 * _smooth(.6, 0, gap) + .75 * _smooth(.45, .95, number)
        return colour, heap * heat * glow


def _scene(slip):
    """slip: 0 is the pile as it was laid, 1 after the upper log has fallen."""
    return [
        Log((-76, 14, 58), (38, 18, -26), 13.5, seed=3, burnt=(14, 64), hot=-.05, turned=.1),
        Log((76, 13, 60), (-36, 51 - 11 * slip, -16), 12.5, seed=4, burnt=(12, 62), hot=-.05,
            turned=.5 + .05 * slip),
        Log((54, 6, -40), (-18 - 12 * slip, 82 - 17 * slip, -2), 6.5, seed=6, burnt=(40, 120), hot=-.85,
            turned=.2, bend=3),
        Log((-30, 11, 42), (20, 13, 66), 5.5, seed=8, burnt=(60, 140), bend=1, hot=.5, turned=.7),
        Stone((-60, 3, 96), (17, 10, 12), 1),
        Stone((-30, 3, 116), (15, 9, 11), 2),
        Stone((3, 2, 124), (17, 8, 11), 3),
        Stone((37, 3, 114), (16, 10, 11), 4),
        Stone((66, 4, 92), (17, 11, 12), 5),
        Ground(),
    ]


# ---- light ----

def _nearest(things, points):
    """The distance to the nearest thing, and the number of that thing."""
    distances = numpy.stack([thing.distance(points) for thing in things])
    return distances.min(axis=0), distances.argmin(axis=0)


def _march(things, rays):
    """Let each ray walk to the first surface. Return where it arrived and at which thing."""
    points = rays - 120 * TO_EYE
    hit = numpy.full(len(points), len(things) - 1)
    walking = numpy.arange(len(points))
    for _ in range(90):
        distance, thing = _nearest(things, points[walking])
        there = distance < .12
        hit[walking[there]] = thing[there]
        # Bumps make the distance a little wrong, so each step is shorter than it says.
        walking, distance = walking[~there], distance[~there]
        points[walking] -= TO_EYE * numpy.minimum(.7 * distance, 12)[:, None]
    return points, hit


def _facing(things, points, hit):
    """The direction each surface faces: the one in which the distance grows fastest."""
    facing = numpy.zeros_like(points)
    for number, thing in enumerate(things):
        mine = hit == number
        for axis in range(3):
            step = numpy.zeros(3, numpy.float32)
            step[axis] = .45
            facing[mine, axis] = thing.distance(points[mine] + step) - thing.distance(points[mine] - step)
    return facing / numpy.maximum(numpy.linalg.norm(facing, axis=1, keepdims=True), 1e-6)


def _openness(things, points, facing):
    """Little light reaches a narrow gap. 1 is an open surface, 0 a deep corner."""
    closed = 0
    for step, weight in ((2, .5), (5, .3), (10, .2)):
        distance, _ = _nearest(things, points + facing * step)
        closed = closed + weight * numpy.clip(1 - distance / step, 0, 1)
    return 1 - closed


def _arrives(things, points, lamp):
    """The part of the light that no log keeps away. A way that only just passes a log is in half shadow."""
    light = numpy.ones(len(points), numpy.float32)
    for log in things:
        if isinstance(log, Log):
            passing, walked = _closest(points, lamp - points, log.start, log.end - log.start)
            # The first steps lead away from the surface itself: that is no shadow.
            light *= 1 - _smooth(log.radius + 1.6, log.radius - 4, passing) * _smooth(2, 14, walked)
    return light


def _closest(points, ways, start, axis):
    """How near each way comes to the axis of a log, and how long the way is up to there."""
    between = points - start
    way_2, axis_2, both = (ways * ways).sum(axis=1), axis @ axis, ways @ axis
    on_way, on_axis = (ways * between).sum(axis=1), between @ axis
    slant = numpy.maximum(way_2 * axis_2 - both ** 2, .001)   # almost 0 when the two are parallel
    part = numpy.clip((both * on_axis - on_way * axis_2) / slant, 0, 1)
    along = numpy.clip((both * part + on_axis) / axis_2, 0, 1)
    part = numpy.clip((both * along - on_way) / way_2, 0, 1)
    gap = points + ways * part[:, None] - start - axis * along[:, None]
    return numpy.linalg.norm(gap, axis=1), part * numpy.sqrt(way_2)


def _lit(things, points, facing, lamp, fades=True):
    """The light one point of a lamp throws on each surface."""
    lamp = numpy.array(lamp, numpy.float32)
    way = lamp - points
    far = numpy.linalg.norm(way, axis=1)
    slope = (way * facing).sum(axis=1) / far
    light = numpy.clip((slope + .12) / 1.12, 0, 1) * _arrives(things, points, lamp)
    return light * 3000 / (far ** 2 + 500) if fades else light


# ---- pictures ----

def _render(slip):
    """All layers of one pose, numbers from 0 to 1.

    lit: the pile in the light of each of the LAMPS. glow: what shines by itself, in three parts.
    shows: how much of the far and of the near flame is to be seen, because nothing stands before it.
    """
    rows, columns = (BOTTOM - TOP) * FINER, (RIGHT - LEFT) * FINER
    y, x = numpy.mgrid[0:rows, 0:columns].astype(numpy.float32)
    x = (x + .5) / FINER + LEFT - SIZE / 2
    y = (y + .5) / FINER - .5 + TOP
    seen = numpy.hypot(x, y + .5 - SIZE / 2) < SIZE / 2 + 1   # the panel is round
    right, up = x[seen][:, None], GROUND - y[seen][:, None]
    rays = right * numpy.array([1, 0, 0], numpy.float32) + up * UP + 300 * TO_EYE

    things = _scene(slip)
    points, hit = _march(things, rays)
    facing = _facing(things, points, hit)
    openness = _openness(things, points, facing)
    colour, glow = numpy.zeros((2, len(points)), numpy.float32)
    for number, thing in enumerate(things):
        colour[hit == number], glow[hit == number] = thing.look(points[hit == number])

    def picture(values):
        """Put the rays back into their places and make one pixel out of each FINER x FINER of them."""
        whole = numpy.zeros((rows, columns), numpy.float32)
        whole[seen] = values
        return whole.reshape(rows // FINER, FINER, columns // FINER, FINER).mean(axis=(1, 3))

    surface = colour * (.25 + .75 * openness)
    lit = [sum(_lit(things, points, facing, lamp) for lamp in lamps) / len(lamps) * surface
           for lamps in LAMPS.values()]
    night = sum(_lit(things, points, facing, lamp, fades=False) for lamp in NIGHT) / len(NIGHT) * surface
    # fire.py never changes the light of the embers, nor would it change that of the night: they share a layer.
    lit[-1] = lit[-1] + NIGHT_LIGHT * night
    depth = points[:, 2]
    shows = _smooth(FAR_FLAMES + 5, FAR_FLAMES - 5, depth), _smooth(NEAR_FLAMES + 6, NEAR_FLAMES - 6, depth)

    glow = picture(glow * (.4 + .6 * openness))
    return {"lit": numpy.stack([picture(layer) for layer in lit]),
            "glow": glow * _groups(),
            "shows": numpy.stack([picture(layer) for layer in shows])}


def _groups():
    """Three soft maps that add up to 1 everywhere: which part of the embers breathes with which breath."""
    hills = numpy.stack([_noise(50 + number, 4, 4, 2)[:BOTTOM - TOP, :RIGHT - LEFT] for number in range(3)])
    share = numpy.exp(3 * hills)
    return share / share.sum(axis=0)


def _blue_noise(side=64, reach=1.5):
    """The numbers 0 to 255 scattered over a square so evenly that neighbours are always far apart.

    fire.py hides the steps between two colours with it. Each number goes to the place where the
    ones before it have left the largest hole: every number throws a soft hill around itself, and
    the next one takes the lowest place. The square repeats without a seam.
    """
    y, x = numpy.minimum(numpy.mgrid[0:side, 0:side], side - numpy.mgrid[0:side, 0:side])
    hill = numpy.exp(-(x * x + y * y) / (2 * reach ** 2))
    crowded = numpy.random.default_rng(1).uniform(0, .001, (side, side))
    order = numpy.empty((side, side))
    for number in range(side * side):
        row, column = numpy.unravel_index(crowded.argmin(), crowded.shape)
        order[row, column] = number
        crowded += numpy.roll(hill, (row, column), axis=(0, 1))
        crowded[row, column] = numpy.inf
    return (order * 256 / side ** 2).astype(numpy.uint8)


def _bytes(layers):
    return numpy.clip(layers * 255 + .5, 0, 255).astype(numpy.uint8)


def make():
    with multiprocessing.Pool(4) as pool:
        poses = pool.map(_render, [number / (POSES - 1) for number in range(POSES)])
    layers = {name: _bytes(numpy.stack([pose[name] for pose in poses])) for name in poses[0]}
    numpy.savez_compressed(PILE, **layers, corner=(TOP, LEFT), grain=_blue_noise())


def look(path):
    """One pose in grey, all lamps on, with the glow beside it."""
    pose = _render(0)
    both = numpy.concatenate((pose["lit"].sum(axis=0) / 2, pose["glow"].sum(axis=0)), axis=1)
    image = Image.fromarray(_bytes(both))
    image.resize((image.width * 3, image.height * 3), Image.LANCZOS).save(path)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        look(sys.argv[1])
    else:
        make()
