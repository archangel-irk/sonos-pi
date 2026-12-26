#!/bin/bash
# Build the installer from the last commit, in the container at home, and hand it to GitHub, which
# tries it on a real Windows. It is not offered to anybody yet: that is the job of release.sh.
#
#   ./build.sh                        build, publish as a candidate, wait for the trial
#   ./build.sh --local                only build: nothing leaves this machine
#   KNOWN_HOLES=accept ./build.sh     build although a library has a known security hole
#
# The key for signing is not used here. The container never sees it, so nothing that runs during a
# build, for example a poisoned library, can take it away. The libraries run in a cell anyway, see
# sealed() in container.sh.
set -euo pipefail
cd "$(dirname "$0")"
source container.sh
die() { echo "$*" >&2; exit 1; }

REPO=archangel-irk/sonos-pi
VERSION="$(sed -n 's/^version = "\(.*\)"/\1/p' src-tauri/Cargo.toml | head -1)"
FILE="Sonosc_${VERSION}_x64-setup.exe"
WORK="$DEV/build"

# What is built has to be what is in the history, or nobody can say later what is in the file.
[ -z "$(git status --porcelain .)" ] || die "Commit first: there are changes in windows/"
! grep -q "\"version\": \"$VERSION\"" latest.json || die "$VERSION is offered already: raise it in Cargo.toml"
grep -qx "## $VERSION" CHANGELOG.md || die "Say in CHANGELOG.md what is new in $VERSION"

SOURCE="$(git rev-parse HEAD)"

prepare_container
inside / "rm -rf $WORK"  # nothing of an earlier build gets into this one
git archive "$SOURCE" . | unpack_into "$WORK"

echo "== Libraries, exactly those of the lock files, with their checksums"
inside "$WORK" "npm ci && npm audit signatures && cd src-tauri && cargo fetch --locked --target $TARGET"

echo "== Known security holes"
inside "$WORK" "npm audit --audit-level=high && cd src-tauri && cargo audit" ||
  [ "${KNOWN_HOLES:-}" = accept ] ||
  die "Update the library, or look whether the hole matters here and run KNOWN_HOLES=accept ./build.sh"

echo "== The installer, in the cell without a network"
# On Linux the Tauri tools ask pkg-config for a Linux library as soon as a program has an icon next
# to the clock, even for an installer for Windows, and give up without it. This answer is enough for
# them; nothing of it gets into the installer.
printf 'Name: ayatana-appindicator3-0.1\nDescription: a stand-in\nVersion: 0\nLibs: -L/nowhere\n' |
  pct exec "$CONTAINER" -- tee "$WORK/ayatana-appindicator3-0.1.pc" >/dev/null
# TMPDIR: one of the tools for Windows forgets hundreds of temporary files, here they go with the rest.
sealed "$WORK" "mkdir tmp; TMPDIR=$WORK/tmp PKG_CONFIG_PATH=$WORK \
  npx --no tauri build --ci --target $TARGET --bundles nsis -- --locked --offline"

# From here on it is always this one file. Everybody who touches it compares its SHA-256.
mkdir -p build
pct exec "$CONTAINER" -- cat "$WORK/src-tauri/target/$TARGET/release/bundle/nsis/$FILE" > "build/$FILE"
SHA256="$(sha256sum < "build/$FILE" | cut -d' ' -f1)"
inside / "rm -rf $WORK"
echo "build/$FILE, $(stat -c %s "build/$FILE") bytes, SHA-256 $SHA256"
[ "${1:-}" != --local ] || exit 0

# release.sh reads from the next commit what was built, so nothing may have come in between.
git diff --quiet "$SOURCE" HEAD -- . || die "windows/ was changed while this was built: build again"

# The branch "candidate" is a single commit without a parent that holds only the installer. The next
# one replaces it, so the repository does not grow by a few megabytes with every version.
blob="$(git hash-object -w "build/$FILE")"
tree="$(printf '100644 blob %s\t%s\n' "$blob" "$FILE" | git mktree)"
installer="$(git commit-tree "$tree" -m "Sonos Controller for Windows $VERSION, to be tried")"

# This file starts the trial, see .github/workflows/try-installer.yml. The address contains the id of
# the commit and not the name of the branch, so it can only ever mean this one file.
cat > candidate.json <<JSON
{
  "version": "$VERSION",
  "url": "https://raw.githubusercontent.com/$REPO/$installer/$FILE",
  "sha256": "$SHA256"
}
JSON
git add candidate.json
git commit -q -m "Windows program $VERSION: built at home, to be tried on Windows" candidate.json
git push -q --atomic origin "+$installer:refs/heads/candidate" HEAD

./trial.sh
echo "Look at the photograph. If all is well, ./release.sh offers $VERSION"
