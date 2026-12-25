"""Shared by the tests. Importing it lets them import the program, one folder up."""
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))


def wait_until(condition, seconds=3):
    """The program works in several threads, so a test waits for a result instead of sleeping."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.005)
    return False
