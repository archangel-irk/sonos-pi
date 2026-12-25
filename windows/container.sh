# Where this program is checked and built: a Linux container on the server at home, and in it ONE
# folder with everything, made by setup.sh. This file is read by check.sh and build.sh.
CONTAINER="${BUILD_GUEST:-150}"
DEV="${SONOSC_DEV:-/opt/sonosc-dev}"
TARGET=x86_64-pc-windows-gnu

# Run a command in a folder of the container, with our versions of Node.js and Rust.
inside() {  # folder, command
  pct exec "$CONTAINER" -- bash -c "set -euo pipefail; export HOME=/root; source $DEV/env; cd '$1'; $2"
}

# The same, but in a cell, for every command that runs code of a library: a library in Rust may run any
# code while it is compiled, and the tools of the window are libraries themselves. In the cell there is
# no network, no NAS (/mnt is empty) and no root. The tools in $DEV can be used but not changed, only
# the folder itself can. What still runs at the end is stopped, so nothing can wait for the next build.
#
# "unshare" gives the command its own network, which is empty, its own view of the folders and its own
# list of running programs. "setpriv" turns root into user 1500, who has no name and no way back.
sealed() {  # folder, command
  pct exec "$CONTAINER" -- unshare --net --mount --pid --fork --kill-child --mount-proc bash -c '
    mount -t tmpfs tmpfs /mnt && chown -R 1500:1500 "$2" &&
    chmod -R a+rX "$1/cargo/registry" && # some libraries come with files that only root may read
    exec setpriv --reuid=1500 --regid=1500 --clear-groups --no-new-privs --bounding-set=-all \
      --inh-caps=-all bash -c "set -euo pipefail; source $1/env; export HOME=$2; cd $2; $3"' \
    sealed "$DEV" "$1" "$2"
}

# Unpack in the container what comes through the pipe as a tar archive.
unpack_into() {  # folder
  pct exec "$CONTAINER" -- bash -c "mkdir -p '$1' && tar -x --no-same-owner -C '$1'"
}

# Make the environment if it is missing, or if other versions are wanted since it was made.
prepare_container() {
  local recipe="setup.sh .nvmrc rust-toolchain.toml"
  if ! cat $recipe | pct exec "$CONTAINER" -- cmp -s - "$DEV/made-from"; then
    echo "Preparing $DEV in the container..." >&2
    tar -c $recipe | unpack_into "$DEV/recipe"
    pct exec "$CONTAINER" -- bash -c "export HOME=/root; '$DEV/recipe/setup.sh' '$DEV'" >&2
  fi
}
