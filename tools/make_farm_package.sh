#!/bin/bash
# Copy the installed plugin to a folder that other Macs can use as it is, for render farm workers.
#
#   tools/make_farm_package.sh DEST [dist folder]
#
# Set HOUDINI_PACKAGE_DIR=DEST/packages on the worker. The package finds the plugin next to itself, so
# DEST can be on a share or be copied anywhere. Works in every build of the Houdini version it was
# built for (22.0 for a 22.0.459 build).
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
[ $# -ge 1 ] || { sed -n '2,7p' "$0" | cut -c3-; exit 2; }
DEST="$1"; DIST="${2:-$HERE/dist}"
[ -f "$DIST/houdini/dso/usd/hdCycles.dylib" ] || { echo "no plugin in $DIST" >&2; exit 1; }
[ -f "$DIST/HOUDINI_BUILD" ] || { echo "$DIST has no HOUDINI_BUILD; build it with build_hdcycles_h22.sh" >&2; exit 1; }
mkdir -p "$DEST/packages" "$DEST/houdini"
# Leaves out the "name 2" copies that iCloud makes
rsync -a --delete --exclude .DS_Store --exclude '* [0-9]' --exclude '* [0-9].*' --exclude packages "$DIST/houdini/" "$DEST/houdini/"
cp "$DIST/HOUDINI_BUILD" "$DEST/HOUDINI_BUILD"
[ ! -f "$DIST/BUILD_INFO.txt" ] || cp "$DIST/BUILD_INFO.txt" "$DEST/BUILD_INFO.txt"
"$HERE/tools/write_package.sh" "$DEST/packages/cycles.json" '$HOUDINI_PACKAGE_PATH/../houdini' \
  "$(cat "$DIST/HOUDINI_BUILD")"
echo "HOUDINI_PACKAGE_DIR=$(cd "$DEST" && pwd)/packages"
