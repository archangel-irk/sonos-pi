"""The temperature of the room for the savers, see savers/air.py.

A small web page on this board reads the sensor. It is not a part of this program: without it there is no
temperature, and that is all.
"""
import json
import threading
import time
import urllib.request

from savers import air

PAGE = "http://localhost:7374"  # {"room_temperature": 23.4}
EVERY = 60                      # seconds


def start():
    threading.Thread(target=_loop, name="thermometer", daemon=True).start()


def _loop():
    while True:
        air.put(_ask())
        time.sleep(EVERY)


def _ask():
    try:
        with urllib.request.urlopen(PAGE, timeout=5) as answer:
            return float(json.load(answer)["room_temperature"])
    except Exception:  # there is no sensor, or it is broken: better no number than an old one
        return None
