#!/bin/bash
# Compile the Metal kernels of this hdCycles install again, for example after a macOS update, and
# check the plugin in every installed Houdini build it serves.
set -o pipefail
cd "$HOME" || exit 1
HDCYCLES_ROOT="$(cd "$(dirname "$0")" && pwd)"
. "$HDCYCLES_ROOT/tools/common.sh"
check_user
echo "Compiling the Metal kernels. This takes a few minutes; the log is in ~/Library/Logs/hdCycles."
code=0; any=0
for d in $(version_dirs | sed -E 's|.*/houdini||'); do
  while IFS=$'\t' read -r build res; do
    [ -n "$build" ] || continue
    any=1
    echo; echo "Houdini $build"
    env -u TMPDIR "$ROOT/tools/precompile_metal.sh" "$res" "$ROOT/houdini$d/packages" 2>&1 | tee -a "$LOG" || code=1
  done <<< "$(houdinis_of "$d")"
done
[ "$any" = 1 ] || { echo "No Houdini that this install serves was found."; exit 1; }
if [ "$code" = 0 ]; then
  echo; echo "Done. You can close this window."
else
  echo; echo "Failed for at least one Houdini build. See the logs in ~/Library/Logs/hdCycles."; exit 1
fi
