#!/bin/bash
# Put the "wrong Houdini version" notice into an installed plugin folder.
#
#   tools/install_mismatch.sh HOUDINI_FOLDER VERSION
#
# VERSION is the Houdini version (22.0) the plugin was built for; a build (22.0.459) counts as its
# version.
# HOUDINI_FOLDER is the plugin's houdini folder (CYCLES_ROOT). One copy per Python that a Houdini
# build may use, since Houdini only runs the pythonrc.py of its own Python.
set -euo pipefail
[ $# -eq 2 ] || { sed -n '2,7p' "$0" | cut -c3-; exit 2; }
HERE="$(cd "$(dirname "$0")" && pwd)"
rm -rf "$1/mismatch"
for v in 3.11 3.12 3.13 3.14 3.15; do
  mkdir -p "$1/mismatch/python${v}libs"
  sed "s/@VERSION@/$(echo "$2" | cut -d. -f1,2)/g" "$HERE/mismatch_pythonrc.py" > "$1/mismatch/python${v}libs/pythonrc.py"
done
