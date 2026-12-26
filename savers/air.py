"""The temperature of the room, for a saver that shows it. thermometer.py puts it in."""

_temperature = None


def put(temperature):
    """temperature: degrees, None: nobody knows."""
    global _temperature
    _temperature = temperature


def latest():
    """Whole degrees, or None."""
    return None if _temperature is None else round(_temperature)
