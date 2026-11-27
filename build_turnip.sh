#!/usr/bin/env bash
# Build an experimental Android ARM64 Mesa Turnip/KGSL driver for Adreno 810.
# Output is an ADPKG-compatible ZIP candidate for Peanuts Native.
set -Eeuo pipefail
trap 'rc=$?; echo "ERROR: build failed (exit $rc) at line ${LINENO}: ${BASH_COMMAND}" >&2; exit "$rc"' ERR

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORK="${WORK:-$ROOT/work}"
OUT="${OUT:-$ROOT/out}"
REPO="${REPO:-https://github.com/whitebelyash/mesa-unified.git}"
BRANCH="${BRANCH:-turnip/gen8}"
MESA_COMMIT="${MESA_COMMIT:-}"
NDK_VERSION="${NDK_VERSION:-r30}"
NDK_SHA1="${NDK_SHA1:-5107f898313790e449e87eee2183d9a20602dee9}"
# API is the NDK compiler target; SDK is Mesa's Android platform SDK;
# MIN_API is the ADPKG compatibility floor. Do not conflate these values.
API="${API:-33}"
SDK="${SDK:-36}"
MIN_API="${MIN_API:-33}"
NAME="${NAME:-Peanuts Native Turnip A810}"
JOBS="${JOBS:-$(nproc)}"

for value in API SDK MIN_API JOBS; do
  v="${!value}"
  [[ "$v" =~ ^[0-9]+$ ]] || { echo "$value must be a positive integer" >&2; exit 2; }
  (( v > 0 )) || { echo "$value must be positive" >&2; exit 2; }
done
(( API >= 26 && SDK >= API && MIN_API >= 26 && MIN_API <= API )) || {
  echo "Require API >= 26, SDK >= API, and 26 <= MIN_API <= API" >&2; exit 2;
}
[[ "$BRANCH" == "turnip/gen8" || "$BRANCH" == refs/* || "$BRANCH" == */* ]] || {
  echo "Unexpected Mesa branch/ref: $BRANCH" >&2; exit 2;
}

mkdir -p "$WORK" "$OUT" "$WORK/pkgconfig"

for cmd in curl unzip sha1sum git pkg-config ninja flex bison glslangValidator zip sha256sum perl python3; do
  command -v "$cmd" >/dev/null 2>&1 || { echo "Missing host tool: $cmd" >&2; exit 2; }
done

# Isolated Python build environment.
python3 -m venv "$WORK/venv"
PY="$WORK/venv/bin/python"
"$PY" -m pip install --disable-pip-version-check --upgrade pip
"$PY" -m pip install --disable-pip-version-check 'meson>=1.3,<2' mako pyyaml packaging
export PATH="$WORK/venv/bin:$PATH"

# Download and verify Google's official NDK r30 Linux archive.
NDK_DIRNAME="android-ndk-${NDK_VERSION}"
NDK="$WORK/$NDK_DIRNAME"
BIN="$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin"
if [[ ! -x "$BIN/llvm-strip" ]]; then
  archive="$WORK/${NDK_DIRNAME}-linux.zip"
  curl -fL --retry 3 --retry-delay 2 \
    "https://dl.google.com/android/repository/${NDK_DIRNAME}-linux.zip" -o "$archive"
  echo "$NDK_SHA1  $archive" | sha1sum -c -
  unzip -q "$archive" -d "$WORK"
  rm -f "$archive"
fi

CC="$BIN/aarch64-linux-android${API}-clang"
CXX="$BIN/aarch64-linux-android${API}-clang++"
for f in "$CC" "$CXX" "$BIN/llvm-ar" "$BIN/llvm-strip" "$BIN/llvm-readelf" "$BIN/ld.lld"; do
  [[ -x "$f" ]] || { echo "Required NDK tool missing: $f" >&2; exit 2; }
done

NDK_MAJOR="$(sed -n 's/^Pkg.Revision *= *\([0-9]*\).*/\1/p' "$NDK/source.properties")"
[[ "$NDK_MAJOR" =~ ^[0-9]+$ ]] || { echo "Cannot determine NDK major version" >&2; exit 2; }

# Fetch the requested branch on every run; never silently build stale source.
SRC="$WORK/mesa"
if [[ ! -d "$SRC/.git" ]]; then
  git clone --filter=blob:none --single-branch --branch "$BRANCH" "$REPO" "$SRC"
fi
cd "$SRC"
if [[ -n "$MESA_COMMIT" ]]; then
  git fetch --prune origin "$BRANCH"
  git fetch origin "$MESA_COMMIT"
  git checkout --detach "$MESA_COMMIT"
else
  git fetch --prune origin "+refs/heads/${BRANCH}:refs/remotes/origin/build-target"
  git checkout --detach refs/remotes/origin/build-target
fi

# Apply only the known NDK r29+ compatibility edits used by community Mesa
# Android builders. Each edit is checked and is idempotent.
if (( NDK_MAJOR >= 29 )); then
  echo "==> Applying NDK r29+ compatibility edits"
  "$PY" "$ROOT/scripts/apply_ndk_compat.py" "$SRC"
fi

# Apply the RAM-efficiency patch against the exact fetched Mesa source.
# The patch is deliberately narrow: retain the normal-sized suballocator cache,
# but release oversized idle BOs instead of pinning them for device lifetime.
PATCH_FILE="$ROOT/patches/0001-tu-suballoc-release-oversized-idle-bo.patch"
[[ -s "$PATCH_FILE" ]] || { echo "Missing RAM-efficiency patch: $PATCH_FILE" >&2; exit 2; }
git apply --check "$PATCH_FILE"
git apply "$PATCH_FILE"
echo "Applied RAM-efficiency patch: release oversized idle suballocator BOs"

FULL_COMMIT="$(git rev-parse HEAD)"
COMMIT="$(git rev-parse --short=12 HEAD)"
MESA_VERSION="$(tr -d '\r\n' < VERSION)"
if [[ ! "$MESA_VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+(-[A-Za-z0-9._+-]+)?$ ]]; then
  echo "Unexpected Mesa VERSION value: '$MESA_VERSION'" >&2; exit 2
fi
printf '#define TUGEN8_DRV_VERSION "v%s-%s"\n' "$MESA_VERSION" "$COMMIT" > src/freedreno/vulkan/tu_version.h

# A810 must be present in the exact source revision. GMEM handling is reported
# separately because the property may be represented differently after rebases.
DEVICE_FILE="src/freedreno/common/freedreno_devices.py"
[[ -f "$DEVICE_FILE" ]] || { echo "Missing Freedreno device table: $DEVICE_FILE" >&2; exit 2; }
grep -Eiq '0x44010000|44010000' "$DEVICE_FILE" || {
  echo "This source revision has no Adreno 810 chip ID (0x44010000); refusing to build." >&2; exit 2;
}
if grep -Eiq 'disable_gmem' src/freedreno; then
  echo "A810/GMEM disable support marker found in Freedreno source."
else
  echo "WARNING: no disable_gmem marker found. Check A810 GMEM behaviour before using this build." >&2
fi
if grep -Eq '576[[:space:]]*\*[[:space:]]*1024|576[[:space:]]*KiB' "$DEVICE_FILE"; then
  echo "A810 576 KiB GMEM marker found."
else
  echo "WARNING: 576 KiB GMEM literal not found in device table; inspect the A810 configuration in this revision." >&2
fi

echo "==> Mesa $MESA_VERSION ($FULL_COMMIT), NDK r$NDK_MAJOR, target API $API, SDK $SDK"

# Isolate host pkg-config lookups: target libraries must not accidentally link
# against x86_64 host packages. Mesa's wrap subprojects provide build deps.
cat > "$WORK/android-aarch64.ini" <<CROSS
[binaries]
ar = '$BIN/llvm-ar'
c = ['$CC']
cpp = ['$CXX', '-fno-exceptions', '-fno-unwind-tables', '-fno-asynchronous-unwind-tables', '--start-no-unused-arguments', '-static-libstdc++', '--end-no-unused-arguments']
c_ld = '$BIN/ld.lld'
cpp_ld = '$BIN/ld.lld'
strip = '$BIN/llvm-strip'
pkg-config = ['env', 'PKG_CONFIG_LIBDIR=$WORK/pkgconfig', 'PKG_CONFIG_PATH=', '/usr/bin/pkg-config']

[host_machine]
system = 'android'
cpu_family = 'aarch64'
cpu = 'armv8'
endian = 'little'
CROSS

# A native file only overrides host build tools. The actual build machine is
# detected by Meson; do not incorrectly declare a host_machine in this file.
cat > "$WORK/native.ini" <<'NATIVE'
[binaries]
c = '/usr/bin/cc'
cpp = '/usr/bin/c++'
NATIVE

rm -rf build-android
meson setup build-android \
  --cross-file "$WORK/android-aarch64.ini" \
  --native-file "$WORK/native.ini" \
  --prefix=/usr \
  --buildtype=release \
  -Dplatforms=android \
  -Dplatform-sdk-version="$SDK" \
  -Dandroid-stub=true \
  -Dvulkan-beta=true \
  -Dvideo-codecs= \
  -Dandroid-libbacktrace=disabled \
  -Degl=disabled \
  -Dgallium-drivers= \
  -Dvulkan-drivers=freedreno \
  -Dfreedreno-kmds=kgsl

meson compile -C build-android -j "$JOBS"

mapfile -t libs < <(find build-android -type f -name libvulkan_freedreno.so -print)
if (( ${#libs[@]} != 1 )); then
  printf 'ERROR: expected exactly one libvulkan_freedreno.so, found %d\n' "${#libs[@]}" >&2
  printf '%s\n' "${libs[@]}" >&2
  exit 1
fi

PKG="$OUT/pkg"
rm -rf "$PKG"
mkdir -p "$PKG"
install -m 0644 "${libs[0]}" "$PKG/libvulkan_freedreno.so"
"$BIN/llvm-strip" "$PKG/libvulkan_freedreno.so"
"$BIN/llvm-readelf" -h "$PKG/libvulkan_freedreno.so" > "$OUT/elf-header.txt"
grep -q 'Machine:.*AArch64' "$OUT/elf-header.txt" || {
  echo "Output library is not an AArch64 ELF" >&2; exit 1;
}
"$BIN/llvm-readelf" -d "$PKG/libvulkan_freedreno.so" > "$OUT/elf-dynamic.txt"

# Generate metadata from the actual source revision. The ADPKG minApi is not
# the Mesa SDK version and is not the compiler target API.
export NAME COMMIT FULL_COMMIT BRANCH MIN_API MESA_VERSION
"$PY" - "$PKG/meta.json" <<'PY'
import json, os, sys
meta = {
    "schemaVersion": 1,
    "name": f"{os.environ['NAME']} ({os.environ['COMMIT']})",
    "description": f"Experimental Mesa Turnip Freedreno KGSL build for Adreno 810; source {os.environ['FULL_COMMIT']}",
    "author": "Mesa and whitebelyash contributors",
    "packageVersion": "1",
    "vendor": "Mesa",
    "driverVersion": os.environ["MESA_VERSION"],
    "minApi": int(os.environ["MIN_API"]),
    "libraryName": "libvulkan_freedreno.so",
}
with open(sys.argv[1], "w", encoding="utf-8") as f:
    json.dump(meta, f, indent=2)
    f.write("\n")
PY

ZIP="$OUT/peanuts-native-turnip-a810-${COMMIT}-api${MIN_API}.zip"
rm -f "$ZIP" "$ZIP.sha256"
(cd "$PKG" && zip -X -9 -q "$ZIP" libvulkan_freedreno.so meta.json)
"$PY" "$ROOT/scripts/verify_driver_zip.py" "$ZIP"
sha256sum "$ZIP" | tee "$ZIP.sha256"
echo "SUCCESS: ADPKG structural candidate: $ZIP"
echo "Mesa commit: $FULL_COMMIT"
echo "NDK target API: $API | Mesa SDK: $SDK | ADPKG minApi: $MIN_API"
echo "Inspect $OUT/elf-dynamic.txt for DT_NEEDED dependencies before device testing."
echo "Build success does NOT establish Vulkan runtime compatibility or game compatibility."
