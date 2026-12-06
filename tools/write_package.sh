#!/bin/bash
# Write a Houdini package file for the plugin.
#
#   tools/write_package.sh FILE CYCLES_ROOT VERSION
#
# VERSION is the Houdini version the plugin was built for, such as 22.0 (a build such as 22.0.459
# counts as its version). The plugin goes on HOUDINI_PATH in every build of that version, which
# all share the same USD, Python and libraries; any other version gets CYCLES_ROOT/mismatch,
# which says what to do. installer/scripts/postinstall writes the same file.
set -euo pipefail
[ $# -eq 3 ] || { sed -n '2,9p' "$0" | cut -c3-; exit 2; }
V="$(echo "$3" | cut -d. -f1,2)"
NEXT="${V%%.*}.$((${V#*.} + 1))"
cat > "$1" <<J
{
  "env": [
    {
      "CYCLES_ROOT": {
        "value": "$2",
        "method": "replace"
      }
    },
    {
      "CYCLES_DEVICE": "METAL"
    }
  ],
  "hpath": [
    { "houdini_version >= '$V' and houdini_version < '$NEXT'": "\$CYCLES_ROOT" },
    { "houdini_version < '$V' or houdini_version >= '$NEXT'": "\$CYCLES_ROOT/mismatch" }
  ]
}
J
