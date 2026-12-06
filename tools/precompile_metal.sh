#!/bin/bash
# Compile Cycles' Metal kernels before they are needed, by rendering two tiny images. Motion blur
# uses a kernel set of its own. Run again after a macOS update, which invalidates the cache.
#
#   tools/precompile_metal.sh [Houdini resources folder] [package folder]
#
# Logs go to ~/Library/Logs/hdCycles. The inherited TMPDIR and working folder are not used: the
# Installer runs its scripts in a sandbox folder that is deleted when it finishes.
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
cd "$HOME" || cd /
unset TMPDIR
RES="${1:-/Applications/Houdini/Houdini22.0.459/Frameworks/Houdini.framework/Versions/Current/Resources}"
PACKAGE="${2:-$HERE/package}"
CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/cycles/kernels"
WORK="${HDCYCLES_WORK_DIR:-$HOME/Library/Caches/hdCycles}"
LOGS="${HDCYCLES_LOG_DIR:-$HOME/Library/Logs/hdCycles}"
[ -x "$RES/bin/husk" ] || { echo "no husk in $RES" >&2; exit 1; }
[ -f "$HERE/tools/precompile.usda" ] || { echo "no precompile.usda in $HERE/tools" >&2; exit 1; }
mkdir -p "$WORK" "$LOGS" || { echo "cannot create $WORK or $LOGS" >&2; exit 1; }

T="$(mktemp -d "$WORK/precompile.XXXXXX")" && [ -d "$T" ] || { echo "cannot make a folder in $WORK" >&2; exit 1; }
trap 'rm -rf "$T"' EXIT
mkdir -p "$T/prefs"
export HOUDINI_USER_PREF_DIR="$T/prefs/__HVER__" HOUDINI_PACKAGE_DIR="$PACKAGE" TMPDIR="$T/"
unset PXR_PLUGINPATH_NAME
echo "$(date '+%F %T') precompiling Metal kernels with $RES/bin/husk, package $PACKAGE"
for kind in still motion; do
  start=$SECONDS; log="$LOGS/precompile-$kind.log"
  if ! "$RES/bin/husk" -R HdCyclesPlugin -f 1 -s "/Render/$kind" -o "$T/$kind.exr" \
       "$HERE/tools/precompile.usda" > "$log" 2>&1 < /dev/null || [ ! -s "$T/$kind.exr" ]; then
    echo "precompiling the $kind kernels failed, see $log" >&2; exit 1
  fi
  "$RES/bin/hoiiotool" --stats "$T/$kind.exr" 2>/dev/null | awk '/Stats Max/ { ok = $3 > 0 } END { exit !ok }' \
    || { echo "the $kind render is black, see $log" >&2; exit 1; }
  echo "$kind kernels: $((SECONDS - start)) s"
done
echo "cache: $CACHE ($(find "$CACHE" -name '*.bin' 2>/dev/null | wc -l | tr -d ' ') files, $(du -sh "$CACHE" 2>/dev/null | cut -f1))"
