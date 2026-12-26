#!/bin/bash
# Put the last commit on the Pi and restart the service.
#
#   ./deploy.sh          deploy HEAD
#   ./deploy.sh <rev>    deploy another commit, e.g. to roll back
#
# "sonosc" is a Host in ~/.ssh/config. Only committed files are sent; nothing is deleted on the Pi.
set -euo pipefail
cd "$(dirname "$0")"

HOST="${SONOSC_HOST:-sonosc}"
DEST=/home/konstantin/sonos-pi
REV="$(git rev-parse --verify "${1:-HEAD}^{commit}")"

if [ -n "$(git status --porcelain)" ]; then
  echo "Note: uncommitted changes are NOT deployed" >&2
fi

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
git archive "$REV" -- . ':(exclude)windows' ':(exclude)__pycache__' | tar -x -C "$TMP"
chmod 755 "$TMP" "$TMP"/init.py "$TMP"/*.sh
echo "$REV" > "$TMP/DEPLOYED"

python3 - "$TMP" <<'PY'
import pathlib, sys
for f in pathlib.Path(sys.argv[1]).rglob("*.py"):
    compile(f.read_text(), f.name, "exec")
PY

rsync -rlpc --itemize-changes "$TMP/" "$HOST:$DEST/"

ssh "$HOST" "bash -s" <<'PI'
set -e
cd /home/konstantin/sonos-pi
VENV=/home/konstantin/sonos-venv
[ -d "$VENV" ] || python3 -m venv --system-site-packages "$VENV"
"$VENV/bin/pip" install -q --disable-pip-version-check -r requirements.txt
if ! cmp -s sonosd.service /etc/systemd/system/sonosd.service; then
  sudo cp sonosd.service /etc/systemd/system/sonosd.service
  sudo systemctl daemon-reload
  echo "Unit updated"
fi
sudo systemctl enable -q sonosd
sudo systemctl restart sonosd
sleep 5
journalctl -u sonosd -n 8 --no-pager -o cat
systemctl is-active sonosd  # the last one: it ends the script if the program does not run
PI
echo "Deployed ${REV:0:7}"
