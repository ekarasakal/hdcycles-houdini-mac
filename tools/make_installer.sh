#!/bin/bash
# Make an unsigned macOS installer of the plugin, for the current user and without a password.
#
#   tools/make_installer.sh [--out FOLDER] [--dist FOLDER]... [--source FOLDER]
# One --dist per Houdini version (default: dist). Each holds a plugin built for one build of a
# Houdini version (its HOUDINI_BUILD file), which serves every build of that version.
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$HERE/dist_installer"; DISTS=(); SRC="$HERE/src/cycles"
while [ $# -gt 0 ]; do
  case "$1" in
    --out) OUT="$2"; shift 2;;
    --dist) DISTS+=("$2"); shift 2;;
    --source) SRC="$2"; shift 2;;
    *) sed -n '2,6p' "$0" | cut -c3-; exit 2;;
  esac
done
[ ${#DISTS[@]} -gt 0 ] || DISTS=("$HERE/dist")

# Houdini version (22.0) and build (22.0.459) of each dist folder, sorted by version
VERSIONS=""; BUILDS=""; declare -a ORDERED=()
for d in "${DISTS[@]}"; do
  [ -f "$d/HOUDINI_BUILD" ] || { echo "$d has no HOUDINI_BUILD; build it with build_hdcycles_h22.sh" >&2; exit 1; }
  echo "$(cut -d. -f1,2 "$d/HOUDINI_BUILD")"$'\t'"$(cat "$d/HOUDINI_BUILD")"$'\t'"$(cd "$d" && pwd)"
done | sort -t. -k1,1n -k2,2n > "${TMPDIR:-/tmp}/hdcycles_dists.$$"
while IFS=$'\t' read -r v b d; do
  case " $VERSIONS " in *" $v "*) echo "two dist folders for Houdini $v" >&2; exit 1;; esac
  VERSIONS="${VERSIONS:+$VERSIONS }$v"; BUILDS="${BUILDS:+$BUILDS, }$b"; ORDERED+=("$v"$'\t'"$d")
done < "${TMPDIR:-/tmp}/hdcycles_dists.$$"
rm -f "${TMPDIR:-/tmp}/hdcycles_dists.$$"
LABEL="$(echo "$VERSIONS" | sed 's/ / and /g')"
ID="org.hdcycles.houdini"; VERSION="$(date +%Y.%m.%d)"
NAME="hdCycles-H$(echo "$VERSIONS" | sed 's/ /-H/g')-$(date +%Y%m%d)-arm64.pkg"
T="$(mktemp -d "${TMPDIR:-/tmp}/hdcycles_pkg.XXXXXX")"
trap 'rm -rf "$T"' EXIT
P="$T/payload"; mkdir -p "$P/tools" "$P/licenses" "$T/scripts" "$T/resources" "$OUT"
fill() { sed -e "s/@VERSIONS@/$VERSIONS/g" -e "s/@LABEL@/$LABEL/g" -e "s/@BUILDS@/$BUILDS/g" \
             -e "s/@ID@/$ID/g" "$1" > "$2"; }

# One folder per Houdini version: houdini22.0/{houdini,packages,HOUDINI_BUILD,BUILD_INFO.txt}
for e in "${ORDERED[@]}"; do
  v="${e%%$'\t'*}"; d="${e#*$'\t'}"
  "$HERE/tools/make_farm_package.sh" "$P/houdini$v" "$d" > /dev/null
  [ "$(lipo -archs "$P/houdini$v/houdini/dso/usd/hdCycles.dylib")" = arm64 ] || { echo "$d is not an arm64 build" >&2; exit 1; }
  grep -q "BUILT_FOR = \"$v\"" "$P/houdini$v/houdini/mismatch/python3.11libs/pythonrc.py" \
    || { echo "no notice for other Houdini versions in $d; rebuild it with build_hdcycles_h22.sh" >&2; exit 1; }
  for f in "$P/houdini$v"/houdini/dso/usd/*.dylib "$P/houdini$v"/houdini/lib/*.dylib; do
    if otool -l "$f" | awk '/LC_RPATH/{r=1} r&&/ path /{print $2; r=0}' | grep -v '^@'; then
      echo "$f has an absolute rpath" >&2; exit 1
    fi
  done
done
FIRST="${ORDERED[0]#*$'\t'}"
cp "$HERE/tools/precompile_metal.sh" "$HERE/tools/precompile.usda" "$P/tools/"
fill "$HERE/installer/scripts/common.sh" "$P/tools/common.sh"
fill "$HERE/installer/uninstall.sh" "$P/tools/uninstall.sh"
cp "$HERE/installer/uninstall.command" "$P/Uninstall hdCycles.command"
cp "$HERE/installer/precompile.command" "$P/Precompile Metal Kernels.command"
fill "$HERE/installer/resources/conclusion.txt" "$P/README.txt"
# What this build changes in Cycles: the patches, their notes, and a page in the Installer
mkdir -p "$P/patches"
for f in "$HERE"/patches/[0-9]*.patch; do case "$f" in *" "[0-9].patch) ;; *) cp "$f" "$P/patches/";; esac; done
python3 "$HERE/tools/gen_patch_notes.py" --format md --out "$P/PATCHES.md" --source "$SRC" --houdini "$BUILDS"
python3 "$HERE/tools/gen_patch_notes.py" --format txt --out "$T/resources/readme.txt" --source "$SRC" --houdini "$LABEL"
cp "$FIRST"/houdini/license/*.txt "$P/licenses/"
cp "$SRC/LICENSE" "$P/licenses/Cycles-LICENSE.txt"
fill "$HERE/installer/resources/notices.txt" "$P/licenses/THIRD-PARTY-NOTICES.txt"
for s in common.sh preinstall postinstall; do fill "$HERE/installer/scripts/$s" "$T/scripts/$s"; done
chmod 755 "$T"/scripts/* "$P"/tools/*.sh "$P/Uninstall hdCycles.command" "$P/Precompile Metal Kernels.command"
for r in welcome conclusion; do fill "$HERE/installer/resources/$r.txt" "$T/resources/$r.txt"; done
{ cat "$P/licenses/THIRD-PARTY-NOTICES.txt"; echo; echo ----; echo; cat "$SRC/LICENSE"; echo
  cat "$P/licenses/Apache2-license.txt"; } > "$T/resources/license.txt"
find "$P" \( -name .DS_Store -o -name '* [0-9]' -o -name '* [0-9].*' \) -print | grep . && { echo "stray files" >&2; exit 1; }
# Nothing in the package may point into the builder's home folder (see the rpath check above)
if grep -rlaF "$HOME/" "$P" "$T/scripts"; then echo "the files above contain $HOME" >&2; exit 1; fi
xattr -cr "$P"

pkgbuild --quiet --root "$P" --scripts "$T/scripts" --identifier "$ID" --version "$VERSION" \
  --install-location "/Library/Application Support/hdCycles" "$T/hdcycles.pkg"
# The Installer looks for the Houdini versions in /Applications/Houdini; one installed elsewhere
# is found by the postinstall script (Spotlight), so a miss here is a warning only.
JSV="$(for v in $VERSIONS; do printf "'%s', " "$v"; done | sed 's/, $//')"
cat > "$T/distribution.xml" <<X
<?xml version="1.0" encoding="utf-8"?>
<installer-gui-script minSpecVersion="2">
  <title>hdCycles for Houdini $LABEL</title>
  <welcome file="welcome.txt"/>
  <readme file="readme.txt"/>
  <license file="license.txt"/>
  <conclusion file="conclusion.txt"/>
  <options customize="never" require-scripts="true" hostArchitectures="arm64"/>
  <domains enable_anywhere="false" enable_currentUserHome="true" enable_localSystem="false"/>
  <volume-check><allowed-os-versions><os-version min="13.0"/></allowed-os-versions></volume-check>
  <installation-check script="check()"/>
  <script><![CDATA[
function check() {
  var base = '/Applications/Houdini/Houdini', versions = [$JSV];
  for (var v = 0; v < versions.length; v++)
    for (var i = 0; i < 2000; i++)
      if (system.files.fileExistsAtPath(base + versions[v] + '.' + i)) return true;
  my.result.type = 'Warning';
  my.result.title = 'No Houdini $LABEL in /Applications/Houdini';
  my.result.message = 'hdCycles works with Houdini $LABEL (any build). None was found in ' +
    '/Applications/Houdini. If Houdini is installed elsewhere, continue: the installer looks ' +
    'for it. Otherwise install Houdini first.';
  return false;
}
]]></script>
  <choices-outline><line choice="default"/></choices-outline>
  <choice id="default" title="hdCycles"><pkg-ref id="$ID"/></choice>
  <pkg-ref id="$ID" version="$VERSION" auth="none">hdcycles.pkg</pkg-ref>
</installer-gui-script>
X
productbuild --quiet --distribution "$T/distribution.xml" --resources "$T/resources" \
  --package-path "$T" "$T/$NAME"
mv -f "$T/$NAME" "$OUT/$NAME"
rm -rf "$T"
ls -lh "$OUT/$NAME" | awk '{print $5, $NF}'
echo "$OUT/$NAME"
