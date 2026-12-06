#!/bin/bash
# Build Blender Cycles' Hydra delegate for Houdini 21.0 and 22.0 on Apple Silicon.
# One build serves every build of its Houdini version (same USD and libraries).
set -euo pipefail

usage() {
  cat <<U
Usage: $0 [options]
  --houdini B|V|PATH|all
                   Houdini build (22.0.459), version (21.0: its newest build), root folder, or
                   all: one build per supported version installed, and with --installer one
                   installer for all of them (default: newest Houdini 22.0 in
                   /Applications/Houdini; --houdini list shows them). Supported: SUPPORTED_LIST
  --prefix PATH    install prefix  (default <workdir>/dist for Houdini 22.0, dist-<version>
                   for the others; build/ and package/ likewise)
  --workdir PATH   where src/, build/, dist/, package/ and logs/ live (default: script directory)
  --commit HASH    Cycles commit   (default 6ea3d9bcd81a24e880f3b0cb71863cc8077c3288)
  --libs PATH      reuse an existing lib/macos_arm64 via symlink, skipping the download
  --jobs N         parallel jobs   (default: all cores)
  --skip-precompile  do not compile the Metal kernels
  --installer      also make the macOS installer in dist_installer/
  --skip-test      skip the husk smoke test
  --force          install even if a running process uses the prefix
U
}
die() { echo "error: $*" >&2; exit 1; }
step() { printf '\n==> %s\n' "$*"; }

HERE="$(cd "$(dirname "$0")" && pwd)"
SUPPORTED="21.0 22.0"   # Houdini versions the patches build against; the last is the main one
ARGS=("$@")
HOUDINI=""
WORKDIR="$HERE"; PREFIX=""; LIBS=""; TEST=1
PRECOMPILE=1; FORCE=0; INSTALLER=0
COMMIT=6ea3d9bcd81a24e880f3b0cb71863cc8077c3288
JOBS="$(sysctl -n hw.ncpu)"
while [ $# -gt 0 ]; do
  case "$1" in
    --houdini) HOUDINI="$2"; shift 2;;
    --prefix) PREFIX="$2"; shift 2;;
    --workdir) mkdir -p "$2"; WORKDIR="$(cd "$2" && pwd)"; shift 2;;
    --commit) COMMIT="$2"; shift 2;;
    --libs) LIBS="$(cd "$2" && pwd)"; shift 2;;
    --jobs) JOBS="$2"; shift 2;;
    --skip-precompile) PRECOMPILE=0; shift;;
    --installer) INSTALLER=1; shift;;
    --skip-test) TEST=0; shift;;
    --force) FORCE=1; shift;;
    -h|--help) usage | sed "s/SUPPORTED_LIST/$SUPPORTED/"; exit 0;;
    *) usage | sed "s/SUPPORTED_LIST/$SUPPORTED/"; exit 2;;
  esac
done

# Houdini: a build number, a version, a folder, all, or the newest Houdini 22.0 installed.
APPS=/Applications/Houdini
MAIN="${SUPPORTED##* }"
houdinis() {  # installed builds of the supported versions (or of version $1), oldest first
  local v
  for v in ${1:-$SUPPORTED}; do ls -d "$APPS/Houdini$v".* 2>/dev/null; done |
    sed "s|.*/Houdini||" | grep -E '^[0-9]+\.[0-9]+\.[0-9]+$' | sort -t. -k1,1n -k2,2n -k3,3n
}
if [ "$HOUDINI" = all ]; then
  [ -z "$PREFIX" ] || die "--prefix does not go with --houdini all"
  # Build the newest build of each supported version, then one installer for all of them
  REST=(); skip=0
  for a in "${ARGS[@]}"; do
    if [ "$skip" = 1 ]; then skip=0; continue; fi
    case "$a" in --houdini) skip=1;; --installer) ;; *) REST+=("$a");; esac
  done
  DISTS=(); BUILT=""
  for v in $SUPPORTED; do
    b="$(houdinis "$v" | tail -1)"
    if [ -z "$b" ]; then echo "Houdini $v: not installed in $APPS, skipped"; continue; fi
    step "Houdini $b"
    "$0" --houdini "$b" ${REST[@]+"${REST[@]}"} || die "the build for Houdini $b failed"
    if [ "$v" = "$MAIN" ]; then DISTS+=(--dist "$WORKDIR/dist"); else DISTS+=(--dist "$WORKDIR/dist-$v"); fi
    BUILT="${BUILT:+$BUILT, }$b"
  done
  [ ${#DISTS[@]} -gt 0 ] || die "no Houdini $SUPPORTED in $APPS"
  if [ "$INSTALLER" = 1 ]; then
    step "Making the installer"
    "$HERE/tools/make_installer.sh" "${DISTS[@]}" --source "$WORKDIR/src/cycles" \
      --out "$WORKDIR/dist_installer" || die "making the installer failed"
  fi
  step "Done"
  echo "Built for Houdini $BUILT; each build serves every build of its version."
  exit 0
fi
case "$HOUDINI" in
  list) houdinis; exit 0;;
  "") HB="$(houdinis "$MAIN" | tail -1)"; [ -n "$HB" ] || die "no Houdini $MAIN in $APPS"; HOUDINI="$APPS/Houdini$HB";;
  /*) HOUDINI="${HOUDINI%/}";;
  *.*.*) HOUDINI="$APPS/Houdini$HOUDINI";;
  *.*) HB="$(houdinis "$HOUDINI" | tail -1)"; [ -n "$HB" ] || die "no Houdini $HOUDINI in $APPS"
       HOUDINI="$APPS/Houdini$HB";;
  *) die "--houdini takes a build (22.0.459), a version (21.0), a folder, all or list";;
esac
HB="$(basename "$HOUDINI")"; HB="${HB#Houdini}"
[[ "$HB" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "$HOUDINI is not a Houdini build folder (Houdini22.0.459)"
HV="${HB%.*}"
case " $SUPPORTED " in *" $HV "*) ;; *) die "Houdini $HV is not supported by this build (supported: $SUPPORTED)";; esac
FW="$HOUDINI/Frameworks/Houdini.framework"; RES="$FW/Versions/Current/Resources"

# dist/, build/ and package/ belong to one Houdini version; the other versions get their own.
SUFFIX=""; [ "$HV" = "$MAIN" ] || SUFFIX="-$HV"
PREFIX="${PREFIX:-$WORKDIR/dist$SUFFIX}"
mkdir -p "$PREFIX" "$WORKDIR/logs" "$WORKDIR/src" "$WORKDIR/package$SUFFIX"; PREFIX="$(cd "$PREFIX" && pwd)"
SRC="$WORKDIR/src/cycles"; BUILD="$WORKDIR/build$SUFFIX"; LOGS="$WORKDIR/logs"
PKGDIR="$WORKDIR/package$SUFFIX"
if [ -f "$PREFIX/HOUDINI_BUILD" ] && [ "$(cut -d. -f1,2 "$PREFIX/HOUDINI_BUILD")" != "$HV" ]; then
  die "$PREFIX holds a build for Houdini $(cat "$PREFIX/HOUDINI_BUILD"); use another --prefix"
fi
# The build folder caches the Houdini path; a newer build of the same version needs a fresh configure
if [ -f "$BUILD/CMakeCache.txt" ] && ! grep -q "^HOUDINI_ROOT:[A-Z]*=$HOUDINI\$" "$BUILD/CMakeCache.txt"; then
  rm -f "$BUILD/CMakeCache.txt"
fi
PATCHES=()
for f in "$HERE"/patches/[0-9]*.patch; do
  case "$f" in *" "[0-9].patch) ;; *) PATCHES+=("$f");; esac  # iCloud makes "name 2.patch" copies
done

step "Checking requirements"
[ "$(uname -s)/$(uname -m)" = Darwin/arm64 ] || die "needs an Apple Silicon Mac"
for c in cmake git python3; do command -v $c >/dev/null || die "$c not found"; done
xcrun -f clang >/dev/null 2>&1 || die "Xcode command line tools not found"
[ -f "$FW/Libraries/libpxr_hd.dylib" ] || die "no Houdini at $HOUDINI"
PY="$(ls -d "$RES"/houdini/python3.*libs 2>/dev/null | head -1 | sed -E 's|.*/python(3\.[0-9]+)libs|\1|')"
USD="$(sed -nE 's/^#define PXR_VERSION ([0-9]+).*/\1/p' "$RES/toolkit/include/pxr/pxr.h" 2>/dev/null)"
[ -z "$USD" ] || USD="$((USD / 100)).$(printf %02d $((USD % 100)))"
echo "Houdini $HB ($HOUDINI), Python ${PY:-?}, USD ${USD:-?}"
echo "prefix $PREFIX, build folder $BUILD"

step "Cycles source ($COMMIT)"
[ -d "$SRC/.git" ] || git clone https://projects.blender.org/blender/cycles.git "$SRC"
# Undo our own patches from an earlier run, newest first. Refuse to touch any other local edit.
for ((i=${#PATCHES[@]}-1; i>=0; i--)); do
  if git -C "$SRC" apply -R --check "${PATCHES[$i]}" 2>/dev/null; then
    git -C "$SRC" apply -R "${PATCHES[$i]}"
  fi
done
git -C "$SRC" diff --quiet --ignore-submodules=all HEAD -- src CMakeLists.txt \
  || die "local edits in $SRC; commit or undo them first"
git -C "$SRC" cat-file -e "$COMMIT^{commit}" 2>/dev/null || git -C "$SRC" fetch origin
git -C "$SRC" checkout -q --detach "$COMMIT"

step "Precompiled libraries"
LIBDIR="$SRC/lib/macos_arm64"
if [ -n "$LIBS" ]; then
  if [ ! "$LIBDIR" -ef "$LIBS" ]; then
    # An empty submodule folder is fine; anything else is left alone.
    if [ -d "$LIBDIR" ]; then rmdir "$LIBDIR" || die "$LIBDIR is not empty"; fi
    ln -s "$LIBS" "$LIBDIR"
  fi
  echo "using $LIBS"
elif [ -f "$LOGS/.libs_$COMMIT" ] && [ -d "$LIBDIR/usd" ]; then
  echo "already downloaded"
else
  command -v git-lfs >/dev/null || die "git-lfs not found (brew install git-lfs)"
  # LFS filters for this call only, leaving ~/.gitconfig alone.
  ( cd "$SRC"
    export GIT_CONFIG_COUNT=4 \
      GIT_CONFIG_KEY_0=filter.lfs.clean GIT_CONFIG_VALUE_0='git-lfs clean -- %f' \
      GIT_CONFIG_KEY_1=filter.lfs.smudge GIT_CONFIG_VALUE_1='git-lfs smudge -- %f' \
      GIT_CONFIG_KEY_2=filter.lfs.process GIT_CONFIG_VALUE_2='git-lfs filter-process' \
      GIT_CONFIG_KEY_3=filter.lfs.required GIT_CONFIG_VALUE_3=true
    # --no-cycles is "make update" minus the source pull, so the pinned commit stays put.
    python3 src/cmake/make_update.py --no-cycles ) > "$LOGS/make_update.log" 2>&1 \
    || die "library download failed, see $LOGS/make_update.log"
  touch "$LOGS/.libs_$COMMIT"
fi

step "Applying patches"
for p in "${PATCHES[@]}"; do
  echo "$(basename "$p")"
  git -C "$SRC" apply "$p" || die "$(basename "$p") does not apply to $COMMIT"
done

step "Configuring"
# Source paths in the binary (assert and log messages) are relative to this folder, so the
# plugin does not carry the builder's home folder.
MAP="-ffile-prefix-map=$HERE/="
cmake -S "$SRC" -B "$BUILD" -DHOUDINI_ROOT="$HOUDINI" -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_C_FLAGS="$MAP" -DCMAKE_CXX_FLAGS="$MAP" \
  -DCMAKE_INSTALL_PREFIX="$PREFIX" > "$LOGS/configure$SUFFIX.log" 2>&1 \
  || { tail -30 "$LOGS/configure$SUFFIX.log"; die "configure failed"; }
grep -E 'Found Houdini|Houdini Python|Found Metal' "$LOGS/configure$SUFFIX.log"

step "Building (log: $LOGS/build$SUFFIX.log)"
cmake --build "$BUILD" --config Release -j"$JOBS" > "$LOGS/build$SUFFIX.log" 2>&1 \
  || { grep -m3 -nE 'error:|Undefined symbols' "$LOGS/build$SUFFIX.log" || true; die "build failed"; }

step "Installing to $PREFIX"
if [ "$FORCE" = 0 ] && [ -f "$PREFIX/houdini/dso/usd/hdCycles.dylib" ] &&
   [ -n "$(lsof -t "$PREFIX"/houdini/dso/usd/*.dylib "$PREFIX"/houdini/lib/*.dylib 2>/dev/null)" ]; then
  die "a running process has $PREFIX/houdini loaded; quit it or pass --force"
fi
cmake --install "$BUILD" > "$LOGS/install$SUFFIX.log" 2>&1 \
  || die "install failed, see $LOGS/install$SUFFIX.log"
"$HERE/tools/write_package.sh" "$PREFIX/houdini/packages/cycles.json" "$PREFIX/houdini" "$HB"
cp "$PREFIX/houdini/packages/cycles.json" "$PKGDIR/cycles.json"
"$HERE/tools/install_mismatch.sh" "$PREFIX/houdini" "$HB"
printf 'Houdini %s\nPython %s\nUSD %s\nCycles %s\nBuilt %s\n' "$HB" "${PY:-?}" "${USD:-?}" "$COMMIT" \
  "$(date '+%F %T')" > "$PREFIX/BUILD_INFO.txt"
echo "$HB" > "$PREFIX/HOUDINI_BUILD"

step "Building the HDAs"
# Built in a temp folder: saving over an HDA makes Houdini write backups next to it.
HT="$(mktemp -d "${TMPDIR:-/tmp}/hdcycles_hda.XXXXXX")"; mkdir -p "$HT/prefs" "$PREFIX/houdini/otls"
HOUDINI_USER_PREF_DIR="$HT/prefs/__HVER__" HOUDINI_PACKAGE_DIR="$HT" \
  "$RES/bin/hython" "$HERE/tools/build_hda.py" "$SRC" "$HT/cycles_rendersettings.hda" > "$LOGS/hda$SUFFIX.log" 2>&1 \
  || { tail -20 "$LOGS/hda$SUFFIX.log"; die "HDA build failed"; }
[ -f "$HT/cycles_rendersettings.hda" ] || { tail -20 "$LOGS/hda$SUFFIX.log"; die "HDA build produced no file"; }
grep -E '^(tabs|skipped)' "$LOGS/hda$SUFFIX.log" || true
cp "$HT/cycles_rendersettings.hda" "$PREFIX/houdini/otls/cycles_rendersettings.hda"
HOUDINI_USER_PREF_DIR="$HT/prefs/__HVER__" HOUDINI_PACKAGE_DIR="$HT" \
  "$RES/bin/hython" "$HERE/tools/build_lops_hda.py" "$HT/cycles_lops.hda" > "$LOGS/lops_hda$SUFFIX.log" 2>&1 \
  || { tail -20 "$LOGS/lops_hda$SUFFIX.log"; die "LOPs HDA build failed"; }
[ -f "$HT/cycles_lops.hda" ] || { tail -20 "$LOGS/lops_hda$SUFFIX.log"; die "LOPs HDA build produced no file"; }
cp "$HT/cycles_lops.hda" "$PREFIX/houdini/otls/cycles_lops.hda"
cp "$HERE/tools/UsdRenderers.json" "$PREFIX/houdini/UsdRenderers.json"

if [ "$PRECOMPILE" = 1 ]; then
  step "Compiling the Metal kernels (minutes the first time)"
  "$HERE/tools/precompile_metal.sh" "$RES" "$PKGDIR" || die "precompiling failed"
fi

if [ "$TEST" = 1 ]; then
  step "husk smoke test (Metal)"
  T="$(mktemp -d "${TMPDIR:-/tmp}/hdcycles_smoke.XXXXXX")"; mkdir -p "$T/prefs"
  # Own prefs folder so an installed Cycles package cannot shadow the one under test.
  export HOUDINI_USER_PREF_DIR="$T/prefs/__HVER__" HOUDINI_PACKAGE_DIR="$PKGDIR"
  unset PXR_PLUGINPATH_NAME CYCLES_DEVICE
  "$RES/bin/husk" --list-renderers > "$T/renderers.log" 2>&1 || true
  grep -q HdCyclesPlugin "$T/renderers.log" || die "husk does not list HdCyclesPlugin"
  CYCLES_LOGGING=1 CYCLES_LOGGING_LEVEL=debug perl -e 'alarm shift; exec @ARGV' 900 \
    "$RES/bin/husk" -R HdCyclesPlugin -V 3 -s /Render/settings -o "$T/smoke.exr" \
    "$HERE/test/smoke.usda" > "$T/husk.log" 2>&1 || die "husk failed, see $T/husk.log"
  grep -q 'Using METAL layout' "$T/husk.log" || die "Metal was not used, see $T/husk.log"
  "$RES/bin/hoiiotool" --stats "$T/smoke.exr" > "$T/stats.log" 2>&1
  grep -E 'Stats (Max|Avg)' "$T/stats.log"
  awk '/Stats Max/ { if ($3 > 0.1) ok=1 } END { exit !ok }' "$T/stats.log" \
    || die "render is black"
  echo "smoke test passed: $T/smoke.exr"
fi

if [ "$INSTALLER" = 1 ]; then
  step "Making the installer"
  "$HERE/tools/make_installer.sh" --dist "$PREFIX" --source "$SRC" \
    --out "$WORKDIR/dist_installer" || die "making the installer failed"
fi

step "Done"
echo "Package file: $PKGDIR/cycles.json (every Houdini $HV build; built with $HB)"
