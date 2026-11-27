# A810 combined memory-stability build

This branch combines the conservative memory-stability guidance from `docs/MEMORY-STABILITY-A810.md` with the repeatable stability test plan in `STABILITY_TEST_PLAN.md`.

**This branch now applies one narrow compiled Turnip allocator change** from `patches/0001-tu-suballoc-release-oversized-idle-bo.patch`. It keeps the existing normal-sized suballocator cache but drops the suballocator's reference to an idle BO larger than that allocator's existing `default_size`, rather than retaining a large one-off allocation indefinitely. Other references (including in-flight users) remain protected by the BO refcount; the kernel reclaims the allocation only when it is no longer in use. This is a conservative retention policy, not a global RAM cap. It does not change Peanuts Native's NVN replay, guest image cache, file-backed memory policy, or Android low-memory-killer behavior. The patch is not yet device-validated.

## Build

Run **Actions → Build Peanuts Native Turnip A810 → Run workflow** on branch `experimental/a810-memory-stability`. Keep defaults: Mesa ref `turnip/gen8`, NDK target API `33`, ADPKG min API `33`, Mesa SDK `36`, and blank Mesa commit. Import only the inner generated `peanuts-native-turnip-a810-*.zip`.

## RAM-efficiency requirements

See [RAM_EFFICIENCY_PLAN.md](RAM_EFFICIENCY_PLAN.md). The target is lower peak driver-owned memory and fewer allocation spikes, measured separately from Peanuts Native's guest image cache. The compiled change specifically prevents oversized idle suballocator BOs from being retained as the one-entry warm cache. It does not yet add allocation telemetry, change heap-budget reporting, or optimize Peanuts Native's image cache. No arbitrary heap cap or unsafe cache purge is enabled.

## Memory policy

Keep Mesa's default GMEM/SYSMEM autotuning. Do not globally force `TU_DEBUG=sysmem`, `TU_DEBUG=gmem`, `TU_AUTOTUNE_FLAGS=big_gmem`, guessed heap sizes, or allocator caps. The optional per-game `TU_DEBUG=sysmem` A/B diagnostic is documented in the stability plan and must not be treated as a default fix.

## Test and rollback

Follow `STABILITY_TEST_PLAN.md`. Require readiness to confirm the custom driver is active and Graphics self-test to pass before testing games. Roll back to System immediately on visual corruption, readiness failure, or instability.

## Scope

The branch includes a targeted Mesa suballocator retention patch plus conservative configuration guidance and a stability test protocol. It does not modify Peanuts Native source, the NVN implementation, or the emulator's file-backed memory manager. Build success and ZIP validation are not runtime compatibility proof.
