# Switch Horizon memory and GPU model: implications for A810 Turnip

Research snapshot: 28 November 2026.

## Firmware version and evidence boundary

Nintendo's UK support page lists Nintendo Switch system version 23.5.0, released 10 November 2026. Its public release notes describe a feature addition and general adjustments/fixes. They do not disclose allocator algorithms, memory budgets, GPU eviction policy, or NVN implementation changes. Therefore this document does not attribute a new memory-management design to 23.5.0.

The technical details below are based on publicly documented/reverse-engineered Horizon and Nvidia GPU interfaces (Switchbrew), not Nintendo source code. They describe observable interfaces and mapping mechanics, not the complete proprietary OS implementation.

## What the public technical material supports

1. **Separate CPU virtual memory and GPU virtual address space.** Horizon userspace has process virtual-address regions. GPU resources are separately mapped into a GPU address space; a CPU pointer is not itself a GPU mapping.
2. **Explicit backing allocation and GPU mapping.** The documented NV services expose nvmap object creation/allocation and GPU address-space operations such as reserve, map, unmap and free. The GPU mapping can specify a buffer offset and mapping size. Resource backing and GPU VA mapping are distinct lifetime concerns.
3. **Explicit GPU submission.** GPU work is submitted through command/FIFO interfaces. This implies resource reuse or destruction must respect outstanding GPU work and synchronization; a resource cannot be recycled just because the CPU has finished recording commands.
4. **Cache visibility is explicit.** The documented mapping path discusses CPU/GPU cache attributes and memory attributes. Cacheability/coherency is part of correctness, not a free performance toggle.
5. **Resource classes share a GPU address space.** The GPU mapping documentation identifies textures, command lists, vertex/index data and shaders as GPU-visible resources. It does not establish one universal pool size or one eviction policy for all classes.

## What must NOT be copied literally into Android Turnip

- Do not port Nintendo nvmap or nvhost ioctls into KGSL. They are different kernel-driver ABIs.
- Do not copy Switch physical RAM, reserved address ranges, page sizes, memory margins or firmware-specific limits to the Snapdragon 7s Gen 3.
- Do not assume the latest firmware release changed the GPU allocator; Nintendo's public notes do not say that.
- Do not unmap/free a BO until all relevant GPU submissions/fences have completed.
- Do not infer that a large guest texture cache is a Turnip BO leak.

## Translation to this project

### Layer ownership

- Peanuts Native owns Switch guest/NVN resource semantics, replay scheduling, guest image cache, and `DM_MEM_FILEBACK_*` policy.
- Mesa Turnip owns host Vulkan BOs, KGSL allocation/import, GPU VA mapping, Vulkan memory types, and driver-side transient/cache resources.
- Android KGSL and the Android memory manager own kernel allocation/reclaim and process-level memory pressure.

A Turnip ICD cannot implement Horizon's guest resource eviction policy. It can only make the host Vulkan representation and its own resource lifetimes correct and measurable.

### Safe implementation sequence

**Phase 1 — preserve correctness and establish trustworthy counters**
- Keep allocator-policy changes disabled.
- Count successful BO backing allocations and final frees at the backend's true lifetime boundary, not every reference drop.
- Track map/unmap separately from allocation/free; one backing BO may be mapped/unmapped more than once.
- Separate internally allocated BOs from imported dma-bufs and deduplicate shared KGSL handles before claiming physical bytes.
- Record allocation size, alignment/page granularity, heap/type, mapping size, and failure reason where the KGSL backend exposes them.
- Track fence/timeline completion and time spent waiting before BO reuse/free.
- Report counters at device teardown and on explicit diagnostic snapshots, without logging per frame.

**Phase 2 — inspect reuse and transient lifetimes**
- Trace Turnip staging/upload/readback BOs from creation through submission completion and final release.
- Reuse only compatible allocations whose previous GPU work has completed.
- Trim only idle/reclaimable caches; never purge resources still referenced by command buffers or pending submissions.
- Do not add a fixed memory cap or eager pool based on the phone's advertised RAM.

**Phase 3 — address the observed Luigi's Mansion 3 pressure at its owner**
- The prior game logs showed Peanuts Native image-cache growth and GPU-written images remaining resident. That evidence is not enough to prove a Turnip allocation leak.
- Add separate guest image-cache telemetry in Peanuts Native: bytes/count by resource class, GPU-written/read-only status, last-use frame, eviction eligibility, pinned/in-flight state, and bytes reclaimed.
- If an image is GPU-written or in-flight, preserve it until a correct synchronization point. Evict/recreate only when guest semantics allow it.
- Measure file-backed page-in/page-out and failures separately from the cache's logical byte count.

**Phase 4 — controlled A/B**
- Use the same game build, scene, shader-cache state, resolution and settings.
- Compare peak guest image bytes, host BO live/peak bytes, imported bytes, staging bytes, MemAvailable, allocation failures, fence waits, and p50/p95/p99/max frame times.
- Keep a change only if it improves peak memory or stability without visual corruption, GPU faults, or worse frame-time tails.

## Current project limitation

This repository builds Mesa Turnip only. It does not contain Peanuts Native's NVN implementation or guest image-cache manager. The correct next code work in this repository is to improve Turnip-side telemetry and audit KGSL allocation/import/map/unmap/fence lifetimes. Guest cache eviction must be implemented in the Peanuts Native source repository.

## Sources

- Nintendo Switch System Update Information (version 23.5.0): https://www.nintendo.com/en-gb/Support/Troubleshooting/Nintendo-Switch-System-Update-Information-1445507.html
- Switchbrew GPU mapping documentation: https://switchbrew.org/wiki/GPU
- Switchbrew NV services and nvhost address-space interfaces: https://switchbrew.org/wiki/NV_services
- Switchbrew userspace memory layout: https://switchbrew.org/wiki/Memory_layout
