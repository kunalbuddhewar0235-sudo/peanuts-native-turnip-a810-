# A810 RAM-efficiency requirements and implementation plan

Target: Adreno 810 / KGSL on an 8 GB Nothing Phone 3a. The objective is to reduce peak resident memory and avoid allocation spikes while preserving correct rendering. Do not trade correctness for an arbitrary low memory number.

## What owns which memory

| Memory/resource | Owning layer | Can this Turnip ZIP fix it? |
|---|---|---|
| Vulkan BOs, driver allocations, transient upload/staging resources | Mesa Turnip | Yes, but only with source-level changes validated against KGSL |
| Vulkan memory heap/budget reporting | Turnip + Android/KGSL | Can report accurately; must not fake a smaller or larger budget |
| NVN guest image cache, GPU-written image retention, guest texture/resource lifetime | Peanuts Native NVN/replay layer | No |
| `DM_MEM_FILEBACK_*` policy | Peanuts Native memory manager | No |
| Android process reclaim / LMK | Android OS | No |

The recent Luigi's Mansion 3 logs showed a rapidly growing image cache and GPU-written images retained by the emulator. That is not proof that Turnip's BO allocator is leaking. Profile the layers separately.

## Required memory-efficient behavior for Turnip

1. **Accurate budgets:** use the real KGSL/Android heap information and supported Vulkan memory-budget data. Never invent heap sizes from the phone's 8 GB marketing RAM or advertise free memory that is not available.
2. **Reuse before allocate:** reuse compatible existing BOs and staging/upload allocations where lifetime and synchronization permit; avoid duplicate transient buffers.
3. **Bound transient lifetime:** release temporary upload/readback resources as soon as GPU completion is known. Do not recycle a resource before its fence/timeline completion.
4. **Avoid eager reservation:** allocate large optional pools lazily; grow in measured increments rather than reserving peak capacity at startup.
5. **Respect pressure:** on allocation failure or memory-pressure signals, fail gracefully or trim reclaimable driver-owned caches; never discard live GPU resources.
6. **No unsafe cache purge:** pipeline, descriptor, shader, and BO caches may only be trimmed when the relevant objects are not in use. Preserve correctness and synchronization.
7. **No hidden copies:** inspect staging, layout-transition, and upload paths for redundant copies before changing them. A zero-copy path is only acceptable when Android gralloc/UBWC and KGSL synchronization are correct.
8. **No arbitrary caps:** do not hard-code 512 MiB/1 GiB limits, force GMEM/SYSMEM, or reduce Vulkan heap reporting to make the app appear memory-efficient.

## Required instrumentation before code changes

For each repeatable scene, capture:
- Vulkan heap size and budget when supported; clearly mark unavailable budget data rather than treating 0 as real free memory.
- Current and peak Turnip BO bytes by heap/type, allocation count, allocation failures, map/unmap count.
- Transient staging/upload bytes and high-water mark.
- Reusable cache bytes, cache hits/misses, and bytes actually reclaimed.
- KGSL allocation failures, GPU faults, and fence wait durations.
- Peanuts Native image-cache bytes and GPU-written image count separately from Turnip BO totals.
- Android MemAvailable and LMK/oom events.

Compare the same game scene and shader-cache state. Report p50/p95/p99/max frame time alongside memory; a RAM optimization that creates long stalls is a regression for this project.

## Implementation order

1. Add counters and logs first; do not change allocator policy in the same commit.
2. Identify which pool causes peak resident memory: Turnip BOs, transient staging, or Peanuts Native image cache.
3. If Turnip-owned memory is responsible, patch only the identified allocator/cache path in the exact Mesa commit. Add tests for reuse, fence-safe reclamation, allocation failure, and cache trimming.
4. If Peanuts Native image-cache retention is responsible, change the NVN/replay resource lifetime and eviction policy in Peanuts Native itself; do not pretend a Mesa ICD change fixes it.
5. Run graphics self-test and repeated same-scene A/B tests. Keep a patch only if peak memory and crash rate improve without visual errors or worse p95/p99 latency.

## Current branch status

The build workflow now disables the experimental oversized-suballocator-BO release patch for a clean measurement baseline (commit e3af706). The patch file remains in the repository but is not applied by the build.

**Instrumentation is not yet implemented.** Source inspection identified the correct lifetime boundaries:
- tu_bo_init_new_explicit_iova() in src/freedreno/vulkan/tu_knl.cc sees successful BO creation after the KGSL backend returns.
- kgsl_bo_finish() in src/freedreno/vulkan/tu_knl_kgsl.cc performs the final release only when the BO refcount reaches zero. Counting calls to the generic tu_bo_finish() would incorrectly count non-final reference drops as freed memory.
- BOs imported through dma-buf and internally allocated BOs both need explicit accounting without double-counting shared handles.

Next implementation step: add per-device atomic current/peak BO-byte counters at the successful allocation and final KGSL destruction boundaries, plus allocation count/failure counters and a compact periodic/final summary. Staging and transient-upload accounting must be instrumented separately; BO totals alone do not identify staging pressure. Do not re-enable the allocator policy patch until a same-scene baseline and A/B run are available.

Peanuts Native source is not present in this repository, so its guest image cache and file-backed memory manager cannot be modified here.

The phone has 8 GB RAM and Peanuts Native's documented baseline is 12 GB or more. A more efficient driver can reduce its own overhead but cannot guarantee Luigi's Mansion 3 will fit within the remaining system memory.
