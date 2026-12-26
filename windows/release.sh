#!/bin/bash
# Offer the installer that build.sh made to the program as an update: sign the file that lies HERE
# with the key that exists only on this machine, and publish it together with latest.json.
#
#   ./release.sh           check everything and show what has changed since the last version
#   ./release.sh 0.2.0     the same, then sign and offer it
#
# The program installs nothing without this signature, and it believes in one for ever: there is no
# way to take it back. So first read what the first form shows. The version is part of what is
# signed, so nobody can pass off an old version, with a mistake that is long repaired, as a new one.
set -euo pipefail
cd "$(dirname "$0")"
export GIT_PAGER=cat
die() { echo "$*" >&2; exit 1; }

KEY="${SONOSC_KEY:-/root/.config/sonosc-release/minisign.key}"
REPO=archangel-irk/sonos-pi

candidate() { sed -n "s/.*\"$1\": \"\(.*\)\".*/\1/p" candidate.json; }
VERSION="$(candidate version)"
INSTALLER="build/Sonosc_${VERSION}_x64-setup.exe"
URL="https://raw.githubusercontent.com/$REPO/downloads/$(basename "$INSTALLER")"

# Two commits, both made by build.sh right after a build: that of the version which is offered now, and
# that of this one. The checks look at them and not at the files here, which may be further already.
offered="$(git log -1 --format=%H -- latest.json)"
BEFORE="$(git log -1 --format=%H "$offered" -- candidate.json)"
BEFORE="${BEFORE:-$offered}" # only for 0.1.3: it was built in another way
BUILT="$(git log -1 --format=%H -- candidate.json)"

echo "== Is it a newer version?"
OLD="$(sed -n 's/^  "version": "\(.*\)".*/\1/p' latest.json)"
[ "$VERSION" != "$OLD" ] && [ "$(printf '%s\n' "$OLD" "$VERSION" | sort -V | tail -1)" = "$VERSION" ] ||
  die "$VERSION is not higher than $OLD, which is offered now"
echo "$OLD -> $VERSION"

echo "== Will this version still be careful with the updates after it?"
updater() {  # commit, setting: what tauri.conf.json said about the updater
  git show "$1:./src-tauri/tauri.conf.json" |
    python3 -c 'import json, sys; print(json.load(sys.stdin)["plugins"]["updater"][sys.argv[1]])' "$2"
}
[ "$(updater "$BUILT" requireSignedVersion)" = True ] ||
  die "requireSignedVersion is not true: an old version could be passed off as a new one"
[ "$(updater "$BUILT" endpoints)" = "$(updater "$BEFORE" endpoints)" ] ||
  die "The endpoints have changed: this version would look for updates somewhere else"
echo "Yes"

echo "== The commits since $OLD"
git log --reverse --date=short --format='%h  %ad  %s' "$BEFORE..$BUILT" -- .
echo "== The changes in the lists of libraries"
git diff -U1 "$BEFORE" "$BUILT" -- package-lock.json src-tauri/Cargo.lock
echo "== What is new, as the window will show it"
# The lines below "## 0.2.0" in CHANGELOG.md, up to the next version.
NOTES="$(git show "$BUILT:./CHANGELOG.md" |
  awk -v version="$VERSION" '/^## / { ours = ($2 == version); next } ours && NF')"
[ -n "$NOTES" ] || die "CHANGELOG.md does not say what is new in $VERSION"
echo "$NOTES"

echo "== Is it the file that was tried on Windows, and did it work there?"
sha256() { sha256sum | cut -d' ' -f1; }
[ "$(sha256 < "$INSTALLER")" = "$(candidate sha256)" ] || die "$INSTALLER is not the file in candidate.json"
./trial.sh

if [ "${1:-}" != "$VERSION" ]; then
  echo "== Nothing is signed yet. If all of this is as it should be: ./release.sh $VERSION"
  exit 0
fi

echo "== Sign it"
# Two files: the installer, and what the window shows about it. See announcement.rs.
python3 - "$VERSION" "$URL" "$NOTES" > build/announcement.json <<'PY'
import json, sys
version, url, notes = sys.argv[1:]
print(json.dumps({"version": version, "url": url, "notes": notes}, ensure_ascii=False))
PY
minisign -S -s "$KEY" -c "sonosc $VERSION" -t "timestamp:$(date +%s)	version:$VERSION" \
  -m "$INSTALLER" build/announcement.json
# Do the signatures fit the public key in the program? If not, every PC would refuse the update.
PUBLIC_KEY="$(updater "$BUILT" pubkey | base64 -d | tail -1)"
for file in "$INSTALLER" build/announcement.json; do
  minisign -V -q -P "$PUBLIC_KEY" -m "$file" || die "This key does not fit the program"
done

# The commit that build.sh put into the branch "candidate" (its id is in the address there) now also
# becomes the branch "downloads". So there is always the installer that is offered, whatever is being
# tried at the moment.
COMMIT="$(basename "$(dirname "$(candidate url)")")"
git push -q origin "+$COMMIT:refs/heads/downloads"

# Say that there is a new version only when its address really gives the file that we signed.
for try in {1..20}; do
  [ "$(curl -sfL "$URL" | sha256)" != "$(candidate sha256)" ] || break
  [ "$try" -lt 20 ] || die "$URL does not give the signed file"
  sleep 15
done

python3 - "$VERSION" "$URL" "$INSTALLER" <<'PY' > latest.json
import base64, json, sys, time
version, url, installer = sys.argv[1:]

def signature(file):
    # Tauri wants the whole signature file, packed once more into base64.
    return base64.b64encode(open(file + ".minisig", "rb").read()).decode()

print(json.dumps({
    # For the updater of Tauri. These lines are not signed, so the program shows none of them.
    "version": version,
    "pub_date": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    "platforms": {"windows-x86_64": {"url": url, "signature": signature(installer)}},
    # The same and what is new, signed. The text has to stay exactly as it is.
    "announcement": {
        "text": open("build/announcement.json").read(),
        "signature": signature("build/announcement.json"),
    },
}, indent=2, ensure_ascii=False))
PY

git commit -q -m "Windows program $VERSION: signed, offered as an update" latest.json
git push -q origin HEAD || die "$VERSION is signed and committed, but not offered yet. Run: git push origin HEAD"
echo "Offered $VERSION: $URL"

# So that nobody has to wait six hours: the controller tells the program to look now. First GitHub has
# to show the new latest.json, it gives out old copies for up to five minutes. If one of the two does
# not work out, the update is offered all the same.
echo "== Tell the program"
for try in {1..30}; do
  curl -sfL "https://raw.githubusercontent.com/$REPO/main/windows/latest.json" | cmp -s - latest.json && break
  [ "$try" -lt 30 ] || { echo "GitHub still shows the old version. The program looks by itself every six hours"; exit 0; }
  sleep 15
done
ssh sonosc sudo systemctl kill -s USR1 sonosd ||
  echo "The controller does not answer. The program looks by itself every six hours"
