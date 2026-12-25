#!/bin/bash
# Check the program for Windows on Linux, in the container at home (see container.sh).
# It compiles everything but makes no installer: that is the job of build.sh.
#
#   ./check.sh            the Rust half: find errors
#   ./check.sh clippy     the Rust half: find errors and ask for advice on the code
#   ./check.sh fmt        the Rust half: put the code in the usual form
#   ./check.sh ui         the window: find errors and build it into dist/ in the container
#   ./check.sh npm ...    run npm there, for example "./check.sh npm install react@latest"
set -euo pipefail
cd "$(dirname "$0")"
source container.sh
THERE=$DEV/src

# One at a time: two checks at once would pull the files away from under each other.
exec {lock}>/run/lock/sonosc-check
flock "$lock"
prepare_container

# What was compiled before stays there, and so do the libraries: they make the next check fast. All
# other files go away first, so none lives on there that was deleted here, or was put there by a library.
inside / "mkdir -p $THERE && cd $THERE &&
  find . \( -path ./node_modules -o -path ./src-tauri/target \) -prune -o ! -type d -exec rm {} +"
tar -c --exclude=target --exclude=gen --exclude=node_modules --exclude=./dist --exclude=./build . |
  unpack_into "$THERE"

# Bring back what a tool changed: the lists of exact library versions, the code only after fmt. The
# names stand on both sides, or the container could send any other file along, for example release.sh.
back() { pct exec "$CONTAINER" -- tar -c -C "$THERE" "$@" | tar -x --no-same-owner "$@"; }

case "${1:-check}" in
  ui)  inside "$THERE" "npm ci"; sealed "$THERE" "npm run build" ;;
  npm) inside "$THERE" "npm ${*:2}"; back package.json package-lock.json ;;
  fmt) inside "$THERE/src-tauri" "cargo fmt"; back src-tauri/src ;;
  *)   # The window is compiled into the program, so without a build of it Rust gets an empty page.
       inside "$THERE" "mkdir -p dist && touch dist/index.html"
       # First load the libraries, and note in Cargo.lock what is new in Cargo.toml. Nothing of theirs
       # runs yet, so it can still be brought back. Then compile.
       inside "$THERE/src-tauri" "cargo fetch --target $TARGET"; back src-tauri/Cargo.lock
       sealed "$THERE" "cd src-tauri && cargo ${1:-check} --target $TARGET --locked --offline" ;;
esac
