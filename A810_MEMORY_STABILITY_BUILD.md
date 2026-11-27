# A810 combined memory-stability build

This branch combines the conservative memory-stability guidance from `docs/MEMORY-STABILITY-A810.md` with the repeatable stability test plan in `STABILITY_TEST_PLAN.md`.

**This is not an allocator patch.** The build still compiles the upstream Mesa Turnip Vulkan ICD. Peanuts Native's NVN replay, guest image cache, file-backed memory policy, and Android low-memory-killer behavior are outside this repository's Turnip library.

## Build

Run **Actions → Build Peanuts Native Turnip A810 → Run workflow** on branch `experimental/a810-memory-stability`. Keep defaults: Mesa ref `turnip/gen8`, NDK target API `33`, ADPKG min API `33`, Mesa SDK `36`, and blank Mesa commit. Import only the inner generated `peanuts-native-turnip-a810-*.zip`.

## RAM-efficiency requirements

See [RAM_EFFICIENCY_PLAN.md](RAM_EFFICIENCY_PLAN.md). The target is lower peak driver-owned memory and fewer allocation spikes, measured separately from Peanuts Native's guest image cache. The plan requires accurate heap budgets, reuse of fence-safe allocations, lazy transient allocation, and trimming only reclaimable resources. No arbitrary heap cap or unsafe cache purge is enabled.

## Memory policy

Keep Mesa's default GMEM/SYSMEM autotuning. Do not globally force `TU_DEBUG=sysmem`, `TU_DEBUG=gmem`, `TU_AUTOTUNE_FLAGS=big_gmem`, guessed heap sizes, or allocator caps. The optional per-game `TU_DEBUG=sysmem` A/B diagnostic is documented in the stability plan and must not be treated as a default fix.

## Test and rollback

Follow `STABILITY_TEST_PLAN.md`. Require readiness to confirm the custom driver is active and Graphics self-test to pass before testing games. Roll back to System immediately on visual corruption, readiness failure, or instability.

## Scope

The branch combines conservative driver configuration guidance and a stability test protocol. It does not modify Peanuts Native source, the NVN implementation, the emulator's file-backed memory manager, or Mesa allocator internals. Build success and ZIP validation are not runtime compatibility proof.
