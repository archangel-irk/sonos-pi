"""Look at a saver without the controller, and measure it.

    python3 -m savers.preview fire sheet.png        24 frames side by side, half a second apart
    python3 -m savers.preview fire sheet.png 0.04   the same, 0.04 seconds apart
    python3 -m savers.preview fire film.webp        a film of 6 seconds, as in savers/films/
    python3 -m savers.preview fire                  only how long one frame takes, best on the Pi
    python3 -m savers.preview random film.webp      a little of the film of every saver
"""
import pathlib
import sys
import time

from PIL import Image, ImageDraw

from savers import NAMES, RANDOM, find
from savers.pixels import SIZE, unpack


def as_seen(picture):
    """The panel is round."""
    image = Image.fromarray(unpack(picture))
    mask = Image.new("L", (SIZE * 4, SIZE * 4))
    ImageDraw.Draw(mask).ellipse((0, 0, SIZE * 4 - 1, SIZE * 4 - 1), fill=255)
    seen = Image.new("RGB", (SIZE, SIZE), (60, 60, 60))
    seen.paste(image, (0, 0), mask.resize((SIZE, SIZE)))
    return seen


def sheet(saver, step):
    whole = Image.new("RGB", (SIZE * 6, SIZE * 4))
    # Every frame is drawn, also those between: what a saver shows can depend on the ones before.
    shown = 0
    for number in range(int(24 * step * saver.FPS) + saver.FPS):
        picture = saver.frame(number / saver.FPS)
        if number / saver.FPS >= shown * step and shown < 24:
            whole.paste(as_seen(picture), (shown % 6 * SIZE, shown // 6 * SIZE))
            shown += 1
    return whole


def film(saver, path, seconds=6):
    """Small and only every second picture: the window on the PC shows it as large as a coin."""
    frames = [as_seen(saver.frame(number / saver.FPS)) for number in range(seconds * saver.FPS)][::2]
    save_film([frame.resize((144, 144), Image.LANCZOS) for frame in frames], path, 2000 // saver.FPS)


def film_of_all(path, seconds=0.8):
    frames, milliseconds = [], []
    for name in NAMES:
        with Image.open(pathlib.Path(__file__).with_name("films") / (name + ".webp")) as film:
            shown = 0
            while shown < seconds * 1000:
                frames.append(film.convert("RGB"))
                milliseconds.append(film.info["duration"])
                shown += film.info["duration"]
                film.seek(film.tell() + 1)
    save_film(frames, path, milliseconds)


def save_film(frames, path, milliseconds):
    """milliseconds: for each frame, one number or a list."""
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=milliseconds, loop=0, quality=80)


def measure(saver, frames=150):
    times = []
    for number in range(frames):
        started = time.perf_counter()
        saver.frame(number / saver.FPS)
        times.append((time.perf_counter() - started) * 1000)
    times = sorted(times[1:])
    print("{}: {:.1f} ms for a frame, the slowest {:.1f} ms, it wants {} frames a second".format(
        type(saver).__name__, times[len(times) // 2], times[-1], saver.FPS))


if __name__ == "__main__":
    chosen = sys.argv[1]
    if chosen == RANDOM:
        film_of_all(sys.argv[2])
    elif len(sys.argv) == 2:
        started_at = time.perf_counter()
        one = find(chosen)()
        print("ready after {:.0f} ms".format((time.perf_counter() - started_at) * 1000))
        measure(one)
    elif sys.argv[2].endswith(".webp"):
        film(find(chosen)(), sys.argv[2])
    else:
        sheet(find(chosen)(), float(sys.argv[3]) if len(sys.argv) > 3 else 0.5).save(sys.argv[2])
