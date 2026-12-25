#!/bin/bash
# Wait until GitHub has tried the installer in candidate.json on a real Windows, and fetch the
# photograph of the screen it took there. Called by build.sh and release.sh; it may also be called alone.
#
# This asks "does it work?", not "is it safe?". Whoever controls GitHub can write any answer here,
# but cannot change the file: only the one that we built is signed.
set -euo pipefail
cd "$(dirname "$0")"
WAIT_MINUTES="${WAIT_MINUTES:-20}"
# The full address and not "origin": nothing is ever fetched from GitHub into our history, so that name
# is only good for pushing. The photograph below is looked at and thrown away.
GITHUB=https://github.com/archangel-irk/sonos-pi

SHA256="$(sed -n 's/.*"sha256": "\(.*\)".*/\1/p' candidate.json)"

# The workflow leaves one commit in the branch "photos", "success <sha256>" or "failure <sha256>".
result() {
  git fetch -q "$GITHUB" photos 2>/dev/null && git log -1 --format=%s FETCH_HEAD | sed -n "s/ $SHA256\$//p"
}

for (( seconds = 0; ; seconds += 20 )); do
  RESULT="$(result || true)"
  [ -z "$RESULT" ] || break
  [ $seconds -gt 0 ] || echo "GitHub installs and starts it on Windows, this takes some minutes..."
  [ $seconds -lt $((WAIT_MINUTES * 60)) ] ||
    { echo "No answer yet: $GITHUB/actions" >&2; exit 1; }
  sleep 20
done

mkdir -p build
rm -f build/window.png
git show FETCH_HEAD:window.png > build/window.png 2>/dev/null || rm -f build/window.png

if [ "$RESULT" != success ]; then
  echo "It did not work on Windows ($RESULT): $GITHUB/actions" >&2
  exit 1
fi
echo "It works on Windows. The photograph: build/window.png"
