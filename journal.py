"""What this program has printed lately. systemd keeps it: `journalctl -u sonosd` on the board shows the same."""
import subprocess

LINES = 500


def read():
    try:
        done = subprocess.run(
            ["journalctl", "--unit=sonosd", "--lines={}".format(LINES), "--no-pager", "--output=short-iso"],
            capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as error:
        return "The journal cannot be read: {}".format(error)  # whoever asked for it reads this instead
    return done.stdout or done.stderr
