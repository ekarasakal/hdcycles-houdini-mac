#!/bin/bash
# Render the test scenes with husk and compare them with tests/reference.
#
#   tests/run_tests.sh [--device metal|cpu|both] [--only NAME,...] [--update] [--houdini RESOURCES]
#                      [--package DIR] [--keep]
#
# --package: folder with the cycles.json to test (default: package, which points at dist).
# --update rewrites the references from the first device. Exit code 0 means everything passed.
# Without --only or --update it also runs framing_test.py and ids_test.py, which need no references.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
RES=/Applications/Houdini/Houdini22.0.459/Frameworks/Houdini.framework/Versions/Current/Resources
PACKAGE="$HERE/../package"; ARGS=()
while [ $# -gt 0 ]; do
  case "$1" in
    --houdini) RES="$2"; shift 2;;
    --package) PACKAGE="$2"; shift 2;;
    -h|--help) sed -n '2,9p' "$0" | cut -c3-; exit 0;;
    *) ARGS+=("$1"); shift;;
  esac
done
[ -x "$RES/bin/hython" ] || { echo "no hython in $RES" >&2; exit 2; }
[ -f "$PACKAGE/cycles.json" ] || { echo "no cycles.json in $PACKAGE" >&2; exit 2; }
PACKAGE="$(cd "$PACKAGE" && pwd)"
T="$(mktemp -d "${TMPDIR:-/tmp}/hdcycles_tests.XXXXXX")"; mkdir -p "$T/prefs"
# Own prefs, so that only the package under test is loaded
export HOUDINI_USER_PREF_DIR="$T/prefs/__HVER__" HOUDINI_PACKAGE_DIR="$PACKAGE"
unset PXR_PLUGINPATH_NAME CYCLES_DEVICE HOUDINI_PATH
"$RES/bin/hython" "$HERE/run_tests.py" --husk "$RES/bin/husk" --work "$T" ${ARGS[@]+"${ARGS[@]}"}; code=$?
# Framing (data window, aperture offset, conform policy, pixel aspect), unless only some tests run
case " ${ARGS[*]-} " in
  *" --only "*|*" --update "*) ;;
  *) "$RES/bin/hython" "$HERE/framing_test.py" --husk "$RES/bin/husk" --work "$T/framing" || code=1
     "$RES/bin/hython" "$HERE/ids_test.py" --husk "$RES/bin/husk" --work "$T/ids" || code=1
     "$RES/bin/hython" "$HERE/fps_test.py" --husk "$RES/bin/husk" --work "$T/fps" || code=1
     "$RES/bin/hython" "$HERE/light_link_overflow_test.py" --husk "$RES/bin/husk" --work "$T/overflow" || code=1;;
esac
exit $code
