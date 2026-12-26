"""The screen savers. Each is a class in a file of its own, savers/fire.py has the class Fire:

    class Fire:
        TITLE = "Campfire"  # the name in the window on the PC
        OPTIONS = ()        # what can be adjusted, see options.py
        FPS = 30            # frames a second it wants

        def __init__(self, ...):
            '''Gets the value of every option by name.'''

        def frame(self, seconds):
            '''seconds: since the saver started. Return the picture, see pixels.py.'''

A saver whose picture grows out of the ones before has a method go_on_from(before) as well. When an option is
changed, the new object gets the old one there, and takes over what was on the screen.

A saver that can move with the music asks for the sound with a method wants_sound(options), and takes it
from sound.py.

Its brightness can be adjusted too, but that is the lamp behind the panel and the work of display.py.
A saver knows nothing about the panel, so `python3 -m savers.preview fire` draws it on any computer.

The panel shows sixty pictures a second. At 30 frames each one stays for exactly two of them. With 25
some would stay for two and some for three, and an even movement would look uneven.
"""
import base64
import importlib
import pathlib

from savers.options import Range

# The files, in the order of the window on the PC.
NAMES = ("matrix", "fire", "nixie", "scope", "spectrum", "deck", "visualizer")

RANDOM = "random"  # not a saver but a choice: another one each time, see schedule.py
CHOICES = *NAMES, RANDOM

BRIGHTNESS = Range("brightness", "Brightness", 100, min=10, max=100)


def find(name):
    """Return the class of a saver. Its work begins only when somebody makes an object of it."""
    module = importlib.import_module("savers." + name)
    return getattr(module, name.capitalize())


def films():
    """For the window on the PC: small films of the savers, by name, as text. New ones are made with
    preview.py, those of the savers that move with the music while an invented song played."""
    folder = pathlib.Path(__file__).with_name("films")
    return {file.stem: base64.b64encode(file.read_bytes()).decode() for file in folder.glob("*.webp")}


def options_of(name):
    """Everything that can be adjusted about a saver."""
    return *find(name).OPTIONS, BRIGHTNESS


def wants_sound(name, options):
    """Does this saver move with the music, when these are the values of its options?"""
    saver = find(name)
    return hasattr(saver, "wants_sound") and saver.wants_sound(options)
