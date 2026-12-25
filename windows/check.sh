#!/bin/bash
# Check the program for Windows on this lab's Linux container, without Windows and without GitHub.
# It compiles everything but builds no installer: that is the job of .github/workflows/windows.yml.
#
#   ./check.sh            find errors
#   ./check.sh clippy     find errors and ask for advice on the code
#   ./check.sh fmt        put the code in the usual form
set -euo pipefail
cd "$(dirname "$0")"
GUEST="${BUILD_GUEST:-150}"   # an LXC container with Rust and gcc-mingw-w64-x86-64
tar -c --exclude=target --exclude=gen src-tauri |
  pct exec "$GUEST" -- bash -c 'mkdir -p /var/tmp/sonosc && tar -x -C /var/tmp/sonosc'
if [ "${1:-}" = fmt ]; then # the only one that changes files: put them in the usual form, bring them back
  pct exec "$GUEST" -- bash -c "export HOME=/root; . /root/.cargo/env; cd /var/tmp/sonosc/src-tauri && cargo fmt && tar -c src Cargo.lock" |
    tar -x --no-same-owner -C src-tauri
  exit
fi
pct exec "$GUEST" -- bash -c "export HOME=/root; . /root/.cargo/env; cd /var/tmp/sonosc/src-tauri && cargo ${1:-check} --target x86_64-pc-windows-gnu"
