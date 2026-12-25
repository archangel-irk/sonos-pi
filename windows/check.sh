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
# Bring back what cargo changed: always the list of exact library versions, the code only after fmt.
back() { pct exec "$GUEST" -- tar -c -C /var/tmp/sonosc/src-tauri "$@" | tar -x --no-same-owner -C src-tauri; }

pct exec "$GUEST" -- bash -c "export HOME=/root; . /root/.cargo/env; cd /var/tmp/sonosc/src-tauri &&
  if [ '${1:-}' = fmt ]; then cargo fmt; else cargo ${1:-check} --target x86_64-pc-windows-gnu; fi"
if [ "${1:-}" = fmt ]; then back src; else back Cargo.lock; fi
