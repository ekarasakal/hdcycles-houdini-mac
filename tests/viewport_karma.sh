#!/bin/bash
# Compare the Solaris viewport with Cycles against Karma XPU on the test scenes. Opens one Houdini
# window with throwaway prefs, which closes itself when done (a few minutes).
#
#   tests/viewport_karma.sh [OUT] [SCENE ...]
#
# Images, <tag>_compare.json and the logs go to OUT (default: a new folder in ~/Library/Caches).
# HDC_WAIT and HDC_LIMIT: see viewport_karma.py.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="${1:-$(mktemp -d "$HOME/Library/Caches/hdcycles_vpkarma.XXXXXX")}"; shift || true
if [ $# -eq 0 ]; then
  set -- material_parity texture_alpha preview_surface materialx karma_materials cylinder_light \
         light_linking instance_primvars curve_basis
fi
SCENES=""
for s in "$@"; do SCENES="$SCENES:$HERE/../test/$s.usda"; done
mkdir -p "$OUT"; OUT="$(cd "$OUT" && pwd)"
HROOT="${HDC_HOUDINI:-$(ls -d /Applications/Houdini/Houdini22.0.* 2>/dev/null | sort -t. -k3,3n | tail -1)}"
HFS_BIN="$HROOT/Frameworks/Houdini.framework/Versions/Current/Resources/bin"
TAG=vp
HDC_SCRIPT=viewport_karma.py HDC_TIMEOUT=$(( $# * 2 * (${HDC_WAIT:-10} + ${HDC_LIMIT:-120}) + 300 )) \
  HDC_EXTRA_ENV="HDC_KARMA=${HDC_KARMA:-Karma_XPU} HDC_SCENES=$SCENES HDC_WAIT=${HDC_WAIT:-10} HDC_LIMIT=${HDC_LIMIT:-120}" \
  "$HERE/viewport_check.sh" "$OUT" "$TAG" Cycles
"$HFS_BIN/hython" "$HERE/viewport_compare.py" "$OUT" "$TAG"
echo "images in $OUT"
