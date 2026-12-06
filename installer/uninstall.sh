#!/bin/bash
# Remove hdCycles. Only what the installer made is deleted.
#   --yes      do not ask
#   --cache    also delete the compiled Metal kernels (other Cycles programs may share them)
. "$(dirname "$0")/common.sh"
YES=0; CACHE=0
for a in "$@"; do case "$a" in --yes) YES=1;; --cache) CACHE=1;; *) sed -n '2,4p' "$0" | cut -c3-; exit 2;; esac; done
[ "$(id -u)" != 0 ] || fail "run this as the user who installed hdCycles"
[ -f "$MARKER" ] || fail "no hdCycles in $ROOT"
! in_use || fail "Houdini is using the plugin. Quit Houdini and try again."
VERSIONS_HERE="$(version_dirs | sed -E 's|.*/houdini||' | tr '\n' ' ')"
echo "This removes hdCycles for Houdini $VERSIONS_HERE from $ROOT"
echo "and the package files it wrote into those Houdini versions' preferences."
if [ "$YES" = 0 ]; then read -r -p "Continue? [y/N] " a; case "$a" in y|Y|yes) ;; *) exit 1;; esac; fi
for version in $VERSIONS_HERE; do
  package="$(package_of "$version")"
  if ours "$package" "$version"; then
    rm -f "$package"; say "removed $package"
    ls "$package".backup-* >/dev/null 2>&1 && say "older package files are kept next to it as cycles.json.backup-*"
  elif [ -f "$package" ]; then
    say "left $package alone, it belongs to another install"
  fi
  envfile="$(env_of "$version")"
  if has_env_block "$envfile" && grep -qF "\"$ROOT/houdini$version/houdini\"" "$envfile"; then
    remove_env_block "$envfile" && say "removed the hdCycles lines from $envfile"
  fi
done
if [ "$CACHE" = 1 ]; then rm -rf "${XDG_CACHE_HOME:-$HOME/.cache}/cycles/kernels"; say "removed the kernel cache"; fi
# bash has read the whole script through the group below, so it can delete itself
{ for version in $VERSIONS_HERE; do rm -rf "$ROOT/houdini$version"; done
  rm -rf "$ROOT/tools" "$ROOT/licenses" "$ROOT/patches"
  rm -f "$MARKER" "$ROOT/README.txt" "$ROOT/PATCHES.md" "$ROOT/Uninstall hdCycles.command" "$ROOT/Precompile Metal Kernels.command" "$ROOT/.DS_Store"
  rmdir "$ROOT" 2>/dev/null
  pkgutil --volume "$HOME" --forget "@ID@" >/dev/null 2>&1
  say "hdCycles is uninstalled"; exit 0; }
