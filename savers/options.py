"""What can be adjusted about a saver. The window on the PC draws a control for each option.

A saver lists its options in OPTIONS, and gets the chosen values when it starts:

    class Scope:
        OPTIONS = (Color("color", "Color", {"cyan": ("Cyan", "#14a0c8"), ...}), Range("speed", "Speed"))

        def __init__(self, color="cyan", speed=100):

The window knows nothing about any saver: it gets the description that described() makes. So a new
option, or a new saver, appears there by itself, without a new version of the program for Windows.
"""


class _Option:
    """id: the name in the saver's constructor. title: for people."""

    def __init__(self, id, title, default):
        self.id, self.title, self.default = id, title, default

    def allows(self, value):
        raise NotImplementedError

    def checked(self, value):
        """value comes from a file or from the PC. What makes no sense becomes the default."""
        return value if self.allows(value) else self.default

    def described(self, value):
        """The option and its present value, for the message to the PC."""
        return {"id": self.id, "title": self.title, "kind": type(self).__name__.lower(), "value": value}


class One(_Option):
    """One of several. choices: {id: title}. Without a default it is the first one."""

    def __init__(self, id, title, choices, default=None):
        super().__init__(id, title, default or next(iter(choices)))
        self.choices = choices

    def allows(self, value):
        return isinstance(value, str) and value in self.choices

    def described(self, value):
        choices = [{"id": id, "title": title} for id, title in self.choices.items()]
        return {**super().described(value), "choices": choices}


class Color(_Option):
    """One of several colours. choices: {id: (title, "#rrggbb")}, the first one is the default.

    Instead of a colour it can be a gradient as in CSS, for a choice that has many colours."""

    def __init__(self, id, title, choices):
        super().__init__(id, title, next(iter(choices)))
        self.choices = choices

    def allows(self, value):
        return isinstance(value, str) and value in self.choices

    def described(self, value):
        choices = [{"id": id, "title": title, "color": color} for id, (title, color) in self.choices.items()]
        return {**super().described(value), "choices": choices}


class Many(_Option):
    """Any of several, or none. choices: {id: title}, all of them are the default."""

    def __init__(self, id, title, choices):
        super().__init__(id, title, list(choices))
        self.choices = choices

    def allows(self, value):
        return isinstance(value, list) and all(isinstance(one, str) and one in self.choices for one in value)

    def described(self, value):
        choices = [{"id": id, "title": title} for id, title in self.choices.items()]
        return {**super().described(value), "choices": choices}


class Switch(_Option):
    """On or off."""

    def allows(self, value):
        return isinstance(value, bool)


class Range(_Option):
    """A number from min to max."""

    def __init__(self, id, title, default=100, min=50, max=200, step=10, unit="%"):
        super().__init__(id, title, default)
        self.min, self.max, self.step, self.unit = min, max, step, unit

    def allows(self, value):
        return isinstance(value, (int, float)) and self.min <= value <= self.max

    def described(self, value):
        return {**super().described(value),
                "min": self.min, "max": self.max, "step": self.step, "unit": self.unit}
