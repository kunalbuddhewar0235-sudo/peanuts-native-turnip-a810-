# Peanuts Native Turnip A810 — v4 build source

This repository builds an **experimental** Android ARM64 Mesa Turnip Vulkan driver for Adreno 810. The source-project ZIP is **not** a driver package. The inner ZIP produced by the build is the file to import into Peanuts Native.

## Important known limits

- Target GPU: Adreno 810 / KGSL (chip ID `0x44010000`), on the Nothing Phone 3a / Snapdragon 7s Gen 3.
- Community A8xx release notes list Adreno 810 but explicitly warn that it can be very slow and glitchy. This is not a performance guarantee.
- Peanuts Native requires Android 13+, ARM64, Adreno and Vulkan 1.3. Its current FAQ says 12 GB RAM or more is documented; gameplay on 8 GB is untested. Your phone has 8 GB, so large builds/games may fail even with a working driver.
- A successful build and a structurally valid ZIP do not prove the GPU driver will load, expose all needed Vulkan features, or run any particular game.
- A full Mesa compile and live phone test are still required; use GitHub Actions for the networked build.

## Horizon firmware reverse-engineering integration

The complete 23.5.0 findings-to-project mapping is tracked in [docs/HORIZON-FIRMWARE-23.5.0-INTEGRATION.md](docs/HORIZON-FIRMWARE-23.5.0-INTEGRATION.md). It covers CPU cache/TLB, zeroing, exceptions/vectors, SVC, scheduler leads, filesystem/cache semantics, firmware inventory, runtime diagnostics, and the Vulkan/KGSL boundary. This is an evidence and implementation register, not a claim that all findings have already been implemented or device-tested. Horizon privileged kernel instructions are not copied into Android userspace.

## Combined memory + stability branch

This branch is `experimental/a810-memory-stability`. It combines the conservative 8 GB profile in [docs/MEMORY-STABILITY-A810.md](docs/MEMORY-STABILITY-A810.md) with [STABILITY_TEST_PLAN.md](STABILITY_TEST_PLAN.md) and [A810_MEMORY_STABILITY_BUILD.md](A810_MEMORY_STABILITY_BUILD.md). It does **not** contain a validated allocator patch or modify Peanuts Native's image cache/file-backed memory manager. No unverified allocator limits or forced GMEM/SYSMEM settings are enabled by default.

## Build settings

Defaults are deliberately separated:

- `API=33`: NDK compiler target API.
- `SDK=36`: Mesa Android platform SDK.
- `MIN_API=33`: minimum Android API written into ADPKG `meta.json`.

The minimum API is not the same thing as Mesa's platform SDK. Override them only when you understand the target Android releases and symbol availability.

## Build on GitHub

1. Open **Actions → Build Peanuts Native Turnip A810 → Run workflow**.
2. Keep defaults initially: branch `turnip/gen8`, target API `33`, min API `33`, SDK `36`.
3. Wait for the build and static package validation to finish.
4. Download the workflow artifact named `peanuts-native-turnip-a810-minapi33`.
5. Extract the outer GitHub artifact archive. Inside it is the installable driver ZIP named `peanuts-native-turnip-a810-<commit>-api33.zip`.
6. **Import that inner driver ZIP**, not the source ZIP and not the outer artifact ZIP.

## Run the build from Termux

Termux is the phone-side controller and artifact verifier. The Mesa cross-build runs on the repository's GitHub Actions Linux x86_64 runner; the existing build script depends on Linux x86_64 NDK host tools and is not a native Termux build.

Install the Termux packages and authenticate GitHub CLI:

```sh
pkg update
pkg install git gh jq python coreutils
gh auth login
termux-setup-storage
git clone https://github.com/kunalbuddhewar0235-sudo/peanuts-native-turnip-a810-.git
cd peanuts-native-turnip-a810-
git checkout experimental/a810-memory-stability
bash termux_build.sh
```

The script dispatches the build with API 33 / SDK 36 / minApi 33, waits for CI, downloads the artifact, checks its SHA-256 and ADPKG/ELF structure, and copies the inner installable ZIP to `~/storage/downloads/PeanutsNative-A810/` so Android file pickers can reach it. It does not install or select the driver automatically.

## Expected installable ZIP layout

Exactly two root entries:

```text
meta.json
libvulkan_freedreno.so
```

`meta.json` is generated from the actual Mesa source version and commit. The root `meta.json` in this source project is only a template and must not be imported.

## Device installation and rollback

In Peanuts Native: **Settings → Graphics → GPU driver → From a file → Pick a zip file**. If it installs, run **Settings → Help → Readiness check** and **Graphics self-test**. Keep **System** as the fallback; selecting System restores the phone's built-in driver for Peanuts Native.

The readiness report identifies the GPU, Vulkan version and whether System or a custom driver was actually used. If a custom driver is selected but fails to load, the game log may show the system driver being used instead.

## What the build validates

- Exact Mesa branch/commit is recorded; stale checkout is not silently reused.
- A810 chip ID must exist in the checked-out source.
- NDK r29+ Android compatibility edits are applied idempotently with source-pattern checks.
- Meson uses an Android ARM64 cross file and a separate native tools file.
- The library must be ELF64, little-endian, AArch64, and ET_DYN.
- ZIP CRC, root entries, JSON metadata and ELF architecture are checked.
- `out/elf-dynamic.txt` records `DT_NEEDED` dependencies for review.

## What remains device-specific

- `DT_NEEDED` dependency resolution in Android's linker namespace.
- Qualcomm gralloc / UBWC handling on this Nothing OS build.
- KGSL ioctl and synchronization behaviour on the phone kernel.
- Vulkan 1.3 feature/extension exposure required by Peanuts Native.
- Readiness check, graphics self-test, and actual game runs.

If import says **Not installed — not a valid driver package**, verify you selected the *inner generated driver ZIP*. The source ZIP has a project directory at its root and no compiled `.so`; it will correctly be rejected.

## Files

- `build_turnip.sh` — cross-build and package script.
- `scripts/apply_ndk_compat.py` — guarded NDK compatibility edits.
- `scripts/verify_driver_zip.py` — ADPKG/ELF structural validator.
- `tests/test_validator.py` — synthetic validator test only, not a fake driver.
- `.github/workflows/build.yml` — GitHub Actions build and artifact upload.
- `docs/MEMORY-STABILITY-A810.md` — conservative memory-stability profile.
- `meta.json` — template only.
