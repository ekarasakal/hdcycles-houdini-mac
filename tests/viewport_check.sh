#!/bin/bash
# Open a Houdini window with throwaway prefs, run tests/viewport_check.py in it and close it.
#
#   tests/viewport_check.sh OUT TAG RENDERER [PACKAGE DIR] [SCENE]
#
# The images, viewport_check.log and Houdini's stderr (HDCYCLES_DEBUG_CAMERA=1) go to OUT.
# HDC_SCRIPT=viewport_interact.py runs the mouse drag and selection checks instead.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
[ $# -ge 3 ] || { sed -n '2,6p' "$0" | cut -c3-; exit 2; }
OUT="$1"; TAG="$2"; RENDERER="$3"; PACKAGE="${4:-$HERE/../package}"; SCENE="${5:-$HERE/../test/properties.usda}"
# HDC_HOUDINI: the Houdini folder (default: the newest Houdini 22.0 in /Applications/Houdini)
HROOT="${HDC_HOUDINI:-$(ls -d /Applications/Houdini/Houdini22.0.* 2>/dev/null | sort -t. -k3,3n | tail -1)}"
[ -d "$HROOT" ] || { echo "no Houdini found; set HDC_HOUDINI" >&2; exit 1; }
HB="${HROOT##*/Houdini}"; HV="${HB%.*}"
APP="$(ls -d "$HROOT"/Houdini\ FX*.app 2>/dev/null | head -1)/Contents/MacOS/houdinifx"
PYLIBS="$(basename "$(ls -d "$HROOT"/Frameworks/Houdini.framework/Versions/Current/Resources/houdini/python3.*libs | head -1)")"
mkdir -p "$OUT"; OUT="$(cd "$OUT" && pwd)"
P="$(mktemp -d "$HOME/Library/Caches/hdcycles_viewport.XXXXXX")"; trap 'rm -rf "$P"' EXIT
mkdir -p "$P/$HV/scripts"
cp "$HERE/${HDC_SCRIPT:-viewport_check.py}" "$P/$HV/scripts/123.py"
if [ -n "${HDC_REALDRAG:-}" ]; then
  # Real mouse events for viewport_interact.py's tumble_long
  clang -O2 -framework ApplicationServices -o "$P/drag_events" "$HERE/drag_events.c"
  export HDC_DRAG_TOOL="$P/drag_events"
fi
mkdir -p "$P/$HV/$PYLIBS"
echo 'import os, time; open(os.environ["HDC_OUT"] + "/viewport_check.log", "a").write(time.strftime("%H:%M:%S ") + os.environ["HDC_TAG"] + " python started\n")' > "$P/$HV/$PYLIBS/pythonrc.py"
# Copy the user's license and first-run answers, so no dialog waits for a click
for f in hserver.opt houdini.pref ui.pref; do
  [ -f "$HOME/Library/Preferences/houdini/$HV/$f" ] && cp "$HOME/Library/Preferences/houdini/$HV/$f" "$P/$HV/" || true
done
SCENE="$(cd "$(dirname "$SCENE")" && pwd)/$(basename "$SCENE")"; PACKAGE="$(cd "$PACKAGE" && pwd)"
cd "$HOME"
env -u PXR_PLUGINPATH_NAME -u CYCLES_DEVICE -u HOUDINI_PATH HOUDINI_USER_PREF_DIR="$P/__HVER__" \
  HOUDINI_PACKAGE_DIR="$PACKAGE" HDCYCLES_DEBUG_CAMERA=1 HOUDINI_ANONYMOUS_STATISTICS=0 ${HDC_EXTRA_ENV:-} \
  HOUDINI_NO_START_PAGE_SPLASH=1 HOUDINI_NO_SPLASH=1 \
  HDC_OUT="$OUT" HDC_TAG="$TAG" HDC_RENDERER="$RENDERER" HDC_SCENE="$SCENE" \
  "$APP" > "$OUT/$TAG.stderr.log" 2>&1 &
PID=$!
# The script quits Houdini itself; stop only this Houdini if it hangs
for _ in $(seq 1 "${HDC_TIMEOUT:-600}"); do kill -0 $PID 2>/dev/null || break; sleep 1; done
if kill -0 $PID 2>/dev/null; then echo "Houdini $PID did not finish, stopping it" >&2; kill $PID; fi
wait $PID 2>/dev/null || true
grep "$TAG" "$OUT/viewport_check.log" | tail -3
