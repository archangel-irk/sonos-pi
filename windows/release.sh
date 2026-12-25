#!/bin/bash
# Offer the version in Cargo.toml to the program as an update: wait until GitHub has built it, sign
# the installer with the key that exists only on this machine, and publish latest.json.
#
# The program installs nothing without our signature, so a file that somebody puts on GitHub later
# is refused. What GitHub itself built is trusted: run this only after your own commit.
set -euo pipefail
cd "$(dirname "$0")"

KEY="${SONOSC_KEY:-/root/.config/sonosc-release/minisign.key}"
REPO=archangel-irk/sonos-pi
WAIT_MINUTES="${WAIT_MINUTES:-0}"   # 0: do not wait, say if it is not ready

VERSION="$(sed -n 's/^version = "\(.*\)"/\1/p' src-tauri/Cargo.toml | head -1)"
FILE="Sonosc_${VERSION}_x64-setup.exe"
URL="https://github.com/$REPO/releases/download/windows-v$VERSION/$FILE"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

until curl -sfL -o "$TMP/$FILE" "$URL"; do
  [ "$WAIT_MINUTES" -gt 0 ] || { echo "Not built yet: $URL" >&2; exit 1; }
  WAIT_MINUTES=$((WAIT_MINUTES - 1))
  sleep 60
done

minisign -S -s "$KEY" -x "$TMP/sig" -c "sonosc $VERSION" \
  -t "timestamp:$(date +%s)	file:$FILE	version:$VERSION" -m "$TMP/$FILE" >/dev/null

python3 - "$VERSION" "$URL" "$TMP/sig" <<'PY' > latest.json
import base64, json, sys, time
version, url, signature = sys.argv[1:]
print(json.dumps({
    "version": version,
    "pub_date": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    "platforms": {"windows-x86_64": {
        "url": url,
        # Tauri wants the whole signature file, packed once more into base64.
        "signature": base64.b64encode(open(signature, "rb").read()).decode(),
    }},
}, indent=2))
PY

git add latest.json
git commit -q -m "Windows program $VERSION: signed, offered as an update" latest.json
git push -q origin HEAD
echo "Offered $VERSION ($(stat -c %s "$TMP/$FILE") bytes): $URL"
