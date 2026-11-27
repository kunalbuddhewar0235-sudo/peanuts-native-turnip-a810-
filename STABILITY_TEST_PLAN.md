# Adreno 810 memory + driver stability test plan

Target: Nothing Phone 3a, Snapdragon 7s Gen 3 / Adreno 810, 8 GB RAM, Android 17 (reported).

This branch combines the repository's conservative memory-stability profile with the A810 driver stability test sequence. It is an experimental Turnip build candidate, not a validated memory fix.

## Important layer boundary

The Turnip library is the host Vulkan driver. Peanuts Native owns NVN translation/replay and its guest image/resource cache. A Turnip build cannot directly change Peanuts Native's file-backed memory manager, image-cache eviction policy, or Android LMK behavior.

The latest Luigi's Mansion 3 logs showed large GPU-written image-cache residency and long frame-time spikes. The repository does not yet identify a safe Turnip allocator change that would correct that behavior.

## Conservative driver profile

- Keep Mesa's normal GMEM/SYSMEM autotuning.
- Do not force `TU_DEBUG=sysmem`, `TU_DEBUG=gmem`, `TU_AUTOTUNE_FLAGS=big_gmem`, heap sizes, or allocator caps globally.
- Do not claim that changing Vulkan heap reporting creates physical RAM.
- Keep Peanuts Native's `DM_MEM_FILEBACK_*` controls separate from Mesa driver settings.
- Close background apps and preserve Android RAM headroom during controlled tests.

## Optional diagnostic only

If Peanuts Native exposes per-game environment variables, compare:
1. Baseline with no Turnip overrides.
2. One diagnostic run with `TU_DEBUG=sysmem` for that game only.

This is not a default memory-saving patch. Keep it only if repeated same-scene tests show fewer crashes without visual corruption or worse frame pacing. Revert after the comparison. Never combine it with `TU_DEBUG=gmem` or other experimental flags.

## Stability test sequence

1. Import only the inner generated ADPKG driver ZIP; keep System driver available.
2. Run Peanuts Native readiness check and record the actual loaded driver and Vulkan version.
3. Run Graphics self-test. Stop and roll back to System if it fails or shows glitches.
4. Test a lightweight game for 3–5 minutes.
5. Test Luigi's Mansion 3 in the same reproducible scene and settings.
6. Repeat once after a full app restart.

Record driver selection, Mesa commit, ZIP SHA-256, scene, elapsed time, FPS/frame-time percentiles, temperature, cache/memory totals, Vulkan errors, KGSL faults, and any Android low-memory-killer evidence.

## Acceptance criteria

- ADPKG ZIP passes structural validation and contains exactly root `meta.json` and `libvulkan_freedreno.so`.
- Readiness confirms the custom driver is actually active and Vulkan 1.3+ is exposed.
- Graphics self-test passes without visual corruption.
- Repeated target-scene tests do not show Vulkan device-lost, KGSL faults, or Android low-memory termination.
- Report p50/p95/p99/max frame time; target 30 FPS means a 33.3 ms frame budget, but report spikes separately.

## Known limitation

The phone has 8 GB RAM, below Peanuts Native's documented 12 GB baseline. A successful compile or import does not prove runtime stability, and this branch does not contain a validated Mesa allocator patch or Peanuts Native memory-manager change. Use System driver for normal play unless the complete test sequence passes.
