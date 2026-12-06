# Shared by the installer scripts. The variables can be set to test outside of the real folders.
#
# The package holds one plugin per Houdini version (major.minor), in ROOT/houdini<version>: all
# builds of a version share their USD, Python and libraries, so one plugin serves all of them.
HOME="${HOME:-$(eval echo "~$(id -un)")}"
VERSIONS="@VERSIONS@"
ROOT="${HDCYCLES_ROOT:-$HOME/Library/Application Support/hdCycles}"
PREFS_BASE="${HDCYCLES_PREFS_BASE:-$HOME/Library/Preferences/houdini}"
LOG="${HDCYCLES_LOG:-$HOME/Library/Logs/hdCycles/install.log}"
MARKER="$ROOT/.hdcycles-install"
mkdir -p "$(dirname "$LOG")" 2>/dev/null
say() { echo "$*"; echo "$(date '+%F %T') $*" >> "$LOG"; }
fail() { say "ERROR: $*"; exit 1; }
check_user() {
  [ "$(id -u)" != 0 ] || fail "run this as the user who runs Houdini, not as root"
  [ "$(uname -m)" = arm64 ] || fail "needs an Apple Silicon Mac"
}
# The Houdini installs on this Mac, one "build<TAB>resources folder" line each, oldest first:
# those in /Applications/Houdini, any other Houdini app Spotlight knows of, and HDCYCLES_HOUDINI
# (Houdini folders separated by :, for installs Spotlight does not index).
find_houdinis() {
  {
    ls -d /Applications/Houdini/Houdini[0-9]* 2>/dev/null
    mdfind "kMDItemCFBundleIdentifier == 'com.sidefx.Houdini*'" 2>/dev/null | while IFS= read -r app; do
      dirname "$app"
    done
    [ -z "${HDCYCLES_HOUDINI:-}" ] || echo "$HDCYCLES_HOUDINI" | tr : "\n"
  } | while IFS= read -r dir; do
    res="${dir%/}/Frameworks/Houdini.framework/Versions/Current/Resources"
    [ -x "$res/bin/husk" ] || continue
    build="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleVersion' "$res/Info.plist" 2>/dev/null)"
    [[ "$build" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || continue
    printf '%s\t%s\n' "$build" "$(cd "$res" && pwd -P)"
  done | sort -u | sort -t. -k1,1n -k2,2n -k3,3n
}
# The installed Houdini builds of one version (21.0), as find_houdinis prints them
houdinis_of() { find_houdinis | awk -F'\t' -v v="$1." 'index($1, v) == 1'; }
# The version after VERSION (22.0 -> 22.1), for the package file's range
next_version() { echo "${1%%.*}.$((${1#*.} + 1))"; }
# Version folders in ROOT (houdini21.0, houdini22.0); older installs used one per build
# (houdini22.0.459) and are left alone
version_dirs() { ls -d "$ROOT"/houdini[0-9]* 2>/dev/null | grep -E '/houdini[0-9]+\.[0-9]+$'; }
in_use() {
  local d
  version_dirs | while IFS= read -r d; do
    lsof -t "$d"/houdini/dso/usd/*.dylib "$d"/houdini/lib/*.dylib 2>/dev/null
  done | grep -q .
}
# The package file Houdini VERSION reads, and whether it is one this install wrote
package_of() { echo "$PREFS_BASE/$1/packages/cycles.json"; }
ours() { [ -f "$1" ] && grep -qF "\"$ROOT/houdini$2/houdini\"" "$1"; }
# Fallback when the packages folder cannot be written (another installer made it as root): a
# marked block in that version's houdini.env, which only that version's builds read
env_of() { echo "$PREFS_BASE/$1/houdini.env"; }
ENV_BEGIN="# hdCycles begin: written by the hdCycles installer, removed by its uninstaller"
ENV_END="# hdCycles end"
has_env_block() { [ -f "$1" ] && grep -qxF "$ENV_BEGIN" "$1"; }
# Remove the block from FILE, keeping the file itself (its owner and mode)
remove_env_block() {
  local file="$1" t
  has_env_block "$file" || return 0
  t="$(mktemp "${TMPDIR:-/tmp}/hdcycles_env.XXXXXX")" || return 1
  awk -v b="$ENV_BEGIN" -v e="$ENV_END" '$0 == b {skip=1; next} skip && $0 == e {skip=0; next} !skip' "$file" > "$t" &&
    cat "$t" > "$file"
  local rc=$?; rm -f "$t"; return $rc
}
