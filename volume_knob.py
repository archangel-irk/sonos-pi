"""The knob: reports turns, and sets the light inside it.

It is an RGB Encoder Breakout: a small chip on the I2C bus counts the steps of the knob and drives
three LEDs. When a step happens the chip pulls a wire (GPIO 4) low, so we never have to ask it
"anything new?" in a loop. https://github.com/pimoroni/ioe-python/blob/master/examples/rotary.py
"""
import threading

import ioexpander

I2C_ADDRESS = 0x0F
INTERRUPT_PIN = 4  # GPIO

# Legs of the chip, fixed by the board
PIN_RED, PIN_GREEN, PIN_BLUE = 1, 7, 2
ENCODER = 1  # the first of the chip's four counters
ENCODER_A, ENCODER_B, ENCODER_C = 12, 3, 11

PERIOD = 255  # an LED is dimmed by blinking fast; this is the number of brightness steps

_chip = ioexpander.IOE(i2c_addr=I2C_ADDRESS, interrupt_pin=INTERRUPT_PIN)
_chip.enable_interrupt_out(pin_swap=True)
_chip.setup_rotary_encoder(ENCODER, ENCODER_A, ENCODER_B, pin_c=ENCODER_C)
_chip.set_pwm_period(PERIOD)
_chip.set_pwm_control(divider=2)  # blink fast enough, the eye sees no flicker
for _pin in (PIN_RED, PIN_GREEN, PIN_BLUE):
    _chip.set_mode(_pin, ioexpander.PWM, invert=True)

# The knob's thread reads turns while the light's thread sets colours. One request to the chip is
# several messages on the bus, and they must not mix.
_chip_lock = threading.Lock()


def set_light(red, green, blue):
    """Each from 0.0 to 1.0."""
    with _chip_lock:
        # load=False: the chip keeps the value and waits, so all three colours change together.
        _chip.output(PIN_RED, round(red * PERIOD), load=False)
        _chip.output(PIN_GREEN, round(green * PERIOD), load=False)
        _chip.output(PIN_BLUE, round(blue * PERIOD))


def listen(on_turn):
    """Call on_turn(steps) for every turn: positive is clockwise, fast turns come as one number."""
    threading.Thread(target=_watch, args=(on_turn,), name="knob", daemon=True).start()


def _watch(on_turn):
    pulled = threading.Event()
    # The callback runs in the GPIO library's own thread, so it only raises a flag.
    _chip.on_interrupt(lambda pin: pulled.set())
    last = 0  # the counter was set to zero above, in setup_rotary_encoder()
    while True:
        try:
            # Looking at the wire once a second as well: the previous run of the program can leave it
            # low, or a pull can be missed, and then no new pull would ever come.
            if not pulled.wait(timeout=1) and not _chip.get_interrupt():
                continue
            pulled.clear()
            with _chip_lock:
                # In this order: a step made after the first line pulls the wire again.
                _chip.clear_interrupt()
                count = _chip.read_rotary_encoder(ENCODER)
            # The counter of the chip has 8 bits: after 127 comes -128. While on_turn() waits for a
            # slow speaker many steps can pass, and a plain difference would take 90 steps down for
            # 166 up. This one is always the shorter way round, -128 to 127.
            steps, last = (count - last + 128) % 256 - 128, count
            if steps:
                on_turn(steps)
        except Exception as error:
            # A dead thread would leave a dead knob in a program that looks healthy.
            print("Knob failed: {!r}".format(error))
