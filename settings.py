"""What can be chosen in the program on the PC. It is kept here, so it works without the PC too."""
import json
import os
import pathlib
from dataclasses import asdict, dataclass, field, replace

import savers
from savers.options import One, Range, Switch

LONGEST = 24 * 60  # minutes


def _hours(first, count):
    return {str(hour % 24): "{:02}:00".format(hour % 24) for hour in range(first, first + count)}


# What can be adjusted about the controller itself. The window draws it like the options of a saver.
LIGHT = Range("light", "Knob light", 100, min=10, max=100)
NIGHT = Switch("night", "Night mode", False)
NIGHT_DETAILS = (
    One("night_begins", "Night begins", _hours(18, 10), default="23"),
    One("night_ends", "Night ends", _hours(4, 9), default="10"),
    Range("night_brightness", "Night brightness", 30, min=10, max=100),
)
CONTROLLER = LIGHT, NIGHT, *NIGHT_DETAILS

_folder = os.environ.get("STATE_DIRECTORY")
_file = pathlib.Path(_folder) / "settings.json" if _folder else None


@dataclass(frozen=True)
class Settings:
    saver: str | None = "matrix"  # None: no saver, the cover stays until the screen goes dark
    saver_after: int = 5          # minutes of silence
    dark_after: int = 60          # minutes of silence, 0: never
    speaker: str | None = None    # the pinned Sonos speaker, None: the one that plays
    # Of the options only what was changed.
    options: dict = field(default_factory=dict)     # {"scope": {"color": "green"}}
    controller: dict = field(default_factory=dict)  # {"night": True}

    def options_of(self, saver):
        """The values of all options of a saver, ready for its constructor."""
        return _values(savers.options_of(saver), self.options.get(saver, {}))

    def of_controller(self):
        return _values(CONTROLLER, self.controller)

    def changed(self, values):
        """Return new settings. values come from a file or from the PC: only what makes sense is taken."""
        new = {}
        if "saver" in values and (values["saver"] is None or values["saver"] in savers.CHOICES):
            new["saver"] = values["saver"]
        if "speaker" in values and isinstance(values["speaker"], str | None):
            new["speaker"] = values["speaker"]
        for name in ("saver_after", "dark_after"):
            if name in values:
                new[name] = max(0, min(LONGEST, int(values[name])))
        if "options" in values:
            new["options"] = {**self.options}
            for name in values["options"].keys() & set(savers.NAMES):
                allowed = _allowed(savers.options_of(name), values["options"][name])
                new["options"][name] = {**self.options.get(name, {}), **allowed}
        if "controller" in values:
            new["controller"] = {**self.controller, **_allowed(CONTROLLER, values["controller"])}
        return replace(self, **new)

    def described(self):
        """For the PC: the settings, and what there is to choose from."""
        controller = self.of_controller()
        return {
            "saver": self.saver, "saver_after": self.saver_after, "dark_after": self.dark_after,
            "savers": [
                *({"id": name, "title": savers.find(name).TITLE,
                   "options": _described(savers.options_of(name), self.options_of(name))} for name in savers.NAMES),
                {"id": savers.RANDOM, "title": "Random", "options": []},
            ],
            # Without a night nobody needs to see when it would begin.
            "controller": _described(CONTROLLER if controller[NIGHT.id] else (LIGHT, NIGHT), controller),
        }


def _values(options, chosen):
    return {option.id: option.checked(chosen.get(option.id, option.default)) for option in options}


def _allowed(options, values):
    """Those of the values that belong to an option and make sense."""
    return {option.id: values[option.id] for option in options
            if option.id in values and option.allows(values[option.id])}


def _described(options, values):
    return [option.described(values[option.id]) for option in options]


def load():
    try:
        return Settings().changed(json.loads(_file.read_text()))
    except Exception:  # the first start, a test, or a broken file
        return Settings()


def save(settings):
    if _file is not None:
        _file.write_text(json.dumps(asdict(settings)))
