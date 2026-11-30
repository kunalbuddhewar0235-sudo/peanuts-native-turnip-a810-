#!/data/data/com.termux/files/usr/bin/bash
# Termux front-end for the A810 build. Mesa itself is compiled on GitHub's
# Linux x86_64 runner; Termux triggers the build and downloads/verifies output.
set -Eeuo pipefail

REPO="kunalbuddhewar0235-sudo/peanuts-native-turnip-a810-"
REF="${REF:-experimental/a810-memory-stability}"
API="${API:-33}"
SDK="${SDK:-36}"
MIN_API="${MIN_API:-33}"
ARTIFACT_NAME="peanuts-native-turnip-a810-minapi${MIN_API}"
DEST="${DEST:-$HOME/storage/downloads/PeanutsNative-A810}"
if [[ "$DEST" == "$HOME/storage/downloads/"* && ! -d "$HOME/storage/downloads" ]]; then
  echo "Shared storage is not set up. Run: termux-setup-storage, then rerun this script." >&2
  exit 2
fi
mkdir -p "$DEST"

for cmd in gh jq python3 sha256sum; do
  command -v "$cmd" >/dev/null 2>&1 || {
    echo "Missing $cmd. Install with: pkg install gh jq python" >&2
    exit 2
  }
done

gh auth status >/dev/null 2>&1 || {
  echo "GitHub CLI is not authenticated. Run: gh auth login" >&2
  exit 2
}

echo "Starting A810 Turnip build from project ref: $REF"
gh workflow run build.yml --repo "$REPO" --ref "$REF" \
  -f branch=turnip/gen8 -f api="$API" -f min_api="$MIN_API" -f sdk="$SDK"

RUN_ID=""
for attempt in $(seq 1 30); do
  RUN_ID="$(gh run list --repo "$REPO" --workflow build.yml --branch "$REF" \
    --event workflow_dispatch --limit 1 --json databaseId --jq '.[0].databaseId // empty')"
  [[ -n "$RUN_ID" ]] && break
  sleep 2
done
[[ -n "$RUN_ID" ]] || {
  echo "Could not find the newly queued workflow run. Check: gh run list --repo $REPO" >&2
  exit 1
}

echo "Watching build run $RUN_ID ..."
gh run watch "$RUN_ID" --repo "$REPO" --exit-status

DOWNLOAD_DIR="$DEST/artifact"
rm -rf "$DOWNLOAD_DIR"
mkdir -p "$DOWNLOAD_DIR"
gh run download "$RUN_ID" --repo "$REPO" --name "$ARTIFACT_NAME" --dir "$DOWNLOAD_DIR"

shopt -s nullglob
packages=("$DOWNLOAD_DIR"/peanuts-native-turnip-a810-*.zip)
(( ${#packages[@]} == 1 )) || {
  echo "Expected exactly one installable driver ZIP; found ${#packages[@]}." >&2
  find "$DOWNLOAD_DIR" -maxdepth 2 -type f -print
  exit 1
}
PACKAGE="${packages[0]}"
SUM_FILE="$PACKAGE.sha256"
[[ -f "$SUM_FILE" ]] || { echo "Missing SHA-256 file: $SUM_FILE" >&2; exit 1; }
EXPECTED="$(awk '{print $1}' "$SUM_FILE")"
ACTUAL="$(sha256sum "$PACKAGE" | awk '{print $1}')"
[[ "$EXPECTED" == "$ACTUAL" ]] || {
  echo "SHA-256 mismatch: expected $EXPECTED, got $ACTUAL" >&2
  exit 1
}

python3 - "$PACKAGE" "$MIN_API" <<'PY'
import json, struct, sys, zipfile
p = sys.argv[1]
expected_min_api = int(sys.argv[2])
with zipfile.ZipFile(p) as z:
    assert z.testzip() is None, "ZIP CRC failure"
    names = set(z.namelist())
    assert names == {"meta.json", "libvulkan_freedreno.so"}, f"unexpected ZIP entries: {names}"
    m = json.loads(z.read("meta.json"))
    assert m.get("schemaVersion") == 1
    assert m.get("libraryName") == "libvulkan_freedreno.so"
    assert m.get("minApi") == expected_min_api, f"unexpected minApi: {m.get('minApi')}"
    b = z.read("libvulkan_freedreno.so")
    assert b[:4] == bytes.fromhex("7f454c46") and b[4] == 2 and b[5] == 1
    typ, machine = struct.unpack_from("<HH", b, 16)
    assert typ == 3 and machine == 183, "not an AArch64 ET_DYN shared library"
    print("PACKAGE PASS:", m["name"], "| Mesa", m["driverVersion"], "|", len(b), "bytes")
PY

cp "$PACKAGE" "$DEST/"
cp "$SUM_FILE" "$DEST/"
echo
echo "SUCCESS"
echo "Installable driver: $DEST/$(basename "$PACKAGE")"
echo "SHA-256: $ACTUAL"
echo "Import this ZIP in Peanuts Native → Settings → Graphics → GPU driver → From a file."
echo "Keep System selected as rollback until Readiness check and Graphics self-test pass."
