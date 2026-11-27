# Adreno 810 stability test plan

This branch is a conservative experimental build candidate, not a claim of improved game compatibility or performance.

## Target device

- Nothing Phone 3a
- Snapdragon 7s Gen 3 / Adreno 810
- 8 GB physical RAM
- Android 17 (reported by the tester)

The project README notes that Peanuts Native currently documents 12 GB RAM or more. Testing on an 8 GB device is outside that documented memory baseline. A driver build cannot increase physical RAM or fix emulator-side image-cache retention.

## Build

Run the existing **Build Peanuts Native Turnip A810** workflow from this branch.

Keep the initial inputs at:
- Mesa branch/ref: `turnip/gen8`
- NDK target API: `33`
- ADPKG min API: `33`
- Mesa Android platform SDK: `36`
- Mesa commit: blank (workflow fetches the current branch head)

Do not change API, SDK, minApi, Mesa commit, or compiler flags together. Record the workflow run URL and artifact SHA-256.

The generated inner driver ZIP must pass the repository validator. A successful build or ZIP validation is only a packaging/ABI check; it does not establish runtime compatibility.

## Install and rollback

1. Keep a copy of the current known-good System-driver configuration.
2. Import only the inner `peanuts-native-turnip-a810-*.zip` from the workflow artifact.
3. Run Peanuts Native's driver readiness check.
4. Run its graphics self-test before opening a game.
5. If the readiness check fails, the self-test shows corruption, or the app becomes unstable, switch the GPU driver back to **System**. Do not keep retrying a failing custom driver.

## Controlled test sequence

Record the exact driver selection, game build, game version, emulator settings, and result for each test.

1. **Load test:** launch Peanuts Native and open the game library; verify no UI corruption.
2. **Short graphics test:** run a lightweight Vulkan test or the emulator graphics self-test.
3. **Game boot:** test a known-light game for 3–5 minutes.
4. **Target game:** test Luigi's Mansion 3 only after the earlier stages pass. Start from the same save/scene and keep graphics settings unchanged.
5. **Repeatability:** repeat the same test once after a full app restart.

Stop at the first failure. Capture the Peanuts Native log and, if Android closes the app, an Android full bug report immediately after reproducing.

## Required observations

- Did readiness identify the custom driver as active?
- Did the graphics self-test pass without visual glitches?
- Did the game stay running, return to the library, or crash?
- Scene and elapsed time until failure.
- Any missing textures, flicker, black screen, or corrupted geometry.
- Phone temperature and approximate FPS, if available.
- Relevant Vulkan errors, linker errors, KGSL faults, or Android low-memory-killer events in logs.

## Do not interpret these as proof of a fix

- Import success does not prove the driver loaded.
- A successful readiness check does not prove a specific game works.
- A structurally valid AArch64 ELF does not prove Android linker or KGSL compatibility.
- A driver change does not fix an emulator image-cache leak or make GPU-written resources safely evictable.
- A single successful launch does not establish stable 30 FPS.

## Current risk note

The tester previously reported visual glitches and crashes with a custom A810 driver. Therefore this branch should remain experimental. Use the System driver for normal play unless the custom build passes the complete sequence above.
