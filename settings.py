"""What can be chosen in the program on the PC. It is kept here, so it works without the PC too."""
import json
import os
import pathlib
from dataclasses import asdict, dataclass, field, replace

import savers

LONGEST = 24 * 60  # minutes

_folder = os.environ.get("STATE_DIRECTORY")
_file = pathlib.Path(_folder) / "settings.json" if _folder else None


@dataclass(frozen=True)
class Settings:
    saver: str | None = "matrix"  # None: no saver, the cover stays until the screen goes dark
    saver_after: int = 5          # minutes of silence
    dark_after: int = 60          # minutes of silence, 0: never
    speaker: str | None = None    # the pinned Sonos speaker, None: the one that plays
    options: dict = field(default_factory=dict)  # {"scope": {"color": "green"}}: only what was changed

    def options_of(self, saver):
        """The values of all options of a saver, ready for its constructor."""
        chosen = self.options.get(saver, {})
        return {option.id: option.checked(chosen.get(option.id, option.default))
                for option in savers.options_of(saver)}

    def changed(self, values):
        """Return new settings. values come from a file or from the PC: only what makes sense is taken."""
        new = {}
        if "saver" in values and (values["saver"] is None or values["saver"] in savers.NAMES):
            new["saver"] = values["saver"]
        if "speaker" in values and isinstance(values["speaker"], str | None):
            new["speaker"] = values["speaker"]
        for name in ("saver_after", "dark_after"):
            if name in values:
                new[name] = max(0, min(LONGEST, int(values[name])))
        if "options" in values:
            new["options"] = {**self.options}
            for name in values["options"].keys() & set(savers.NAMES):
                new["options"][name] = {**self.options.get(name, {}), **_allowed(name, values["options"][name])}
        return replace(self, **new)

    def described(self):
        """For the PC: the settings, and what there is to choose from."""
        return {
            "saver": self.saver, "saver_after": self.saver_after, "dark_after": self.dark_after,
            "savers": [self._describe(name) for name in savers.NAMES],
        }

    def _describe(self, name):
        values = self.options_of(name)
        return {"id": name, "title": savers.find(name).TITLE,
                "options": [option.described(values[option.id]) for option in savers.options_of(name)]}


def _allowed(name, values):
    """The options of this saver that exist and make sense."""
    return {option.id: values[option.id] for option in savers.options_of(name)
            if option.id in values and option.allows(values[option.id])}


def load():
    try:
        return Settings().changed(json.loads(_file.read_text()))
    except Exception:  # the first start, a test, or a broken file
        return Settings()


def save(settings):
    if _file is not None:
        _file.write_text(json.dumps(asdict(settings)))
