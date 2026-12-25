"""The lamp behind the round screen.

The chip switches it on and off 20000 times a second, too fast to see. The longer it is on each time,
the brighter it looks. Dimming the lamp makes black darker too, and dark colours in a picture cannot:
such a panel always lets a little of the light behind it through.

The chip does that without our program, once the pin belongs to it, see config.txt in README.md.
https://docs.kernel.org/driver-api/pwm.html
"""
import pathlib
import time

PERIOD = 50_000  # nanoseconds from one switching on to the next

_chip = pathlib.Path("/sys/class/pwm/pwmchip0")
_lamp = _chip / "pwm1"  # the chip has two such outputs, the lamp hangs on the second one


def start():
    if not _lamp.exists():
        (_chip / "export").write_text("1")
        time.sleep(0.5)  # until the system has given the new files to the group gpio
    (_lamp / "period").write_text(str(PERIOD))
    (_lamp / "enable").write_text("1")


def shine(percent):
    # To our eyes half of the light is not half as bright, so the light goes with the square.
    share = (percent / 100) ** 2
    (_lamp / "duty_cycle").write_text(str(round(PERIOD * share)))
