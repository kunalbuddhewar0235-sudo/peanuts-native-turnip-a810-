# Adreno 810 memory-stability profile

This project targets an 8 GB Nothing Phone 3a. The profile is deliberately conservative: it does not force a GMEM/SYSMEM path, change Vulkan heap reporting, or impose a guessed allocation cap.

## Why this is conservative

Turnip uses both on-chip GMEM tile storage and system-memory-backed resources. GMEM is not the same thing as Android RAM. Forcing SYSMEM can increase external-memory traffic; forcing GMEM can expose device-specific tile/GMEM bugs. The driver should keep Mesa's normal autotuning unless a repeatable device test proves otherwise.

The A810 target's GMEM size and KGSL behavior must come from the exact Mesa device table and phone kernel. Do not hard-code a heap size based on the phone's 8 GB physical RAM.

## Baseline profile (recommended)

- Keep Turnip's default rendering/autotune behavior.
- Do not set `TU_DEBUG=sysmem`, `TU_DEBUG=gmem`, `TU_AUTOTUNE_FLAGS=big_gmem`, or experimental allocator overrides globally.
- Keep Peanuts Native's file-backed memory controls separate from Vulkan driver settings. They are emulator policy, not Mesa driver allocation limits.
- Close background apps before a test; do not change multiple memory variables between runs.
- Use the same game scene, resolution, driver, and shader-cache state for comparisons.

## Controlled diagnostic A/B test

Only if Peanuts Native exposes per-game environment variables, compare these two runs:

1. **A — baseline:** remove all Turnip-specific overrides and run the same scene.
2. **B — SYSMEM diagnostic only:** set `TU_DEBUG=sysmem` for that game only, then repeat the scene.

SYSMEM is a diagnostic comparison, not a recommended memory-saving setting. Keep it only if it demonstrably reduces crashes without introducing rendering errors or worse frame pacing. Revert it after the test.

Do not combine this with `TU_DEBUG=gmem` or other flags. The runtime support for debug flags varies by Mesa version.

## Evidence required before allocator changes

Before changing Turnip's allocator or buffer sizes, collect:

- exact Mesa commit and driver ZIP SHA-256;
- Peanuts Native readiness report and graphics self-test;
- full game log for the same reproducible scene;
- Android memory pressure / LMK evidence around the crash;
- whether the failure is host-RAM pressure, KGSL allocation failure, GPU fault, or an application crash.

A driver-side allocator patch should only follow evidence identifying the responsible allocation path. Blindly reducing heaps, buffer sizes, or cache sizes can cause Vulkan out-of-device-memory errors, corruption, or new crashes.

## Current status

This is a safe test protocol, not a claim that runtime memory usage has already been reduced. The current repository builds an upstream Mesa Turnip library; it does not yet contain a validated A810-specific allocator optimization. A real allocator change needs review against the exact Mesa source commit and on-device testing.
