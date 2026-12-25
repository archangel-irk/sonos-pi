#!/bin/bash
# Everything this program is built with, in ONE folder: Node.js, Rust, their libraries and caches.
# Delete the folder and nothing is left of it; run this again and all of it is back.
#
#   ./setup.sh ~/sonosc-dev          makes the folder (Linux; it takes less than a minute)
#   source ~/sonosc-dev/env          this terminal now uses what is in it
#
# The versions of Node.js and Rust are not here but in .nvmrc and rust-toolchain.toml, where nvm and
# rustup find them on any computer. Only what makes a program for Windows on Linux has to come from
# the system: a linker, the maker of the installer, and a small tool that the Tauri tools ask for.
#
#   apt install --no-install-recommends gcc-mingw-w64-x86-64 nsis pkgconf python3
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
folder="$(realpath -m "${1:?which folder?}")"

# These three come from GitHub, so we name their exact content and not only a version: somebody who
# takes over such a project can move a version to another content, but not a hash.
NVM_COMMIT=2c3c81460220c3164d991cfcd68f130dc85e25e2   # v0.42.0
AUDIT_VERSION=0.23.0
AUDIT_SHA256=4f01c74ed84b2dffd0b1d37012a62cdf2a92c96e25bdf8eec7fcc0d4d3eb7811
PLUGIN_VERSION=0.6.1
PLUGIN_SHA256=83aede92017ac290a7f2bd606b01950cab2c0e88093d5f2dc9d2ae83bd94db96
download() {  # address, SHA-256, file
  curl -fsSL -o "$3" "$1"
  echo "$2  $3" | sha256sum --check --quiet
}

mkdir -p "$folder"
cat > "$folder/env" <<ENV
export NVM_DIR="$folder/nvm" npm_config_cache="$folder/npm" XDG_CACHE_HOME="$folder/cache"
export RUSTUP_HOME="$folder/rustup" CARGO_HOME="$folder/cargo" NODE_COMPILE_CACHE="$folder/cache/node"
export PATH="$folder/node/bin:$folder/cargo/bin:\$PATH"
ENV
source "$folder/env"

# The version managers. Their own installers would write into ~/.bashrc; here they must not.
git init -q "$NVM_DIR"
git -C "$NVM_DIR" fetch -q --depth 1 https://github.com/nvm-sh/nvm "$NVM_COMMIT"
git -C "$NVM_DIR" -c advice.detachedHead=false checkout -q "$NVM_COMMIT"
[ -x "$CARGO_HOME/bin/rustup" ] ||
  curl -fsS https://sh.rustup.rs | sh -s -- -q -y --no-modify-path --default-toolchain none >/dev/null

# The versions this program wants. "nvm install" reads .nvmrc, rustup reads rust-toolchain.toml.
cd "$here"
set +u; source "$NVM_DIR/nvm.sh" --no-use; nvm install --no-progress; set -u
ln -sfn "$NVM_DIR/versions/node/v$(cat .nvmrc)" "$folder/node"
rustup toolchain install

# cargo-audit knows the reported security holes of Rust libraries; npm can do the same by itself.
audit="cargo-audit-x86_64-unknown-linux-musl-v$AUDIT_VERSION"
download "https://github.com/rustsec/rustsec/releases/download/cargo-audit%2Fv$AUDIT_VERSION/$audit.tgz" \
  "$AUDIT_SHA256" "$folder/audit.tgz"
tar -xzf "$folder/audit.tgz" -C "$CARGO_HOME/bin" --strip-components=1 --no-same-owner "$audit/cargo-audit"

# The one thing that the Tauri tools download when they make an installer. They look for it here first,
# and they have to find it: the build runs without a network, see sealed() in container.sh. When a new
# version of them wants a newer one, the build stops there; its name and hash are in their source,
# https://github.com/tauri-apps/tauri/blob/dev/crates/tauri-bundler/src/bundle/windows/nsis/mod.rs
download "https://github.com/tauri-apps/nsis-tauri-utils/releases/download/nsis_tauri_utils-v$PLUGIN_VERSION/nsis_tauri_utils.zip" \
  "$PLUGIN_SHA256" "$folder/plugin.zip"
python3 -m zipfile -e "$folder/plugin.zip" "$XDG_CACHE_HOME/tauri/NSIS-plugins/nsis_tauri_utils-$PLUGIN_VERSION"
rm "$folder/audit.tgz" "$folder/plugin.zip"

for tool in x86_64-w64-mingw32-gcc makensis pkg-config; do
  command -v $tool >/dev/null || echo "Missing: $tool, see the apt line in setup.sh" >&2
done

# So that the other scripts see when one of these files has changed and the folder is out of date.
cat setup.sh .nvmrc rust-toolchain.toml > "$folder/made-from"
echo "node $(node --version), $(rustc --version)"
