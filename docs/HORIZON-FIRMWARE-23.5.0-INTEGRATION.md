# Horizon firmware 23.5.0 findings — integration register

Status: **analysis and integration plan; no firmware-derived runtime behaviour is enabled by this document alone.**

Target project: Peanuts Native Turnip/KGSL package for Nothing Phone 3a, Snapdragon 7s Gen 3 / Adreno 810. The source evidence is the user's consolidated Nintendo Switch firmware 23.5.0 report, which contains 26 source reports. This register keeps every reported subsystem in scope and records where it belongs. It deliberately distinguishes observed disassembly from interpretation and from implementation.

## 1. Source coverage

The master report indexes these 26 source reports:

- cache-function-context.txt
- complete-kernel-followup.txt
- kernel-followup-investigation.txt
- switch-runtime-diagnostics-20261130-090833.txt
- switch-runtime-diagnostics-20261130-091236.txt
- switch-runtime-diagnostics-20261130-091839.txt
- switch-runtime-diagnostics-20261130-093522.txt
- TX1_boot-firmware-redundancy.txt
- cache-function-context.txt (download copy)
- complete-kernel-followup.txt (download copy)
- complete-switch-runtime-report.txt
- firmware-stage1-inventory.txt
- horizon-zeroing-cache-topology.txt
- kernel-exception-deep-analysis.txt
- kernel-exception-extract-log.txt
- kernel-priority-analysis.txt
- kernel-priority-run-log.txt
- kernel-vector-analysis-log.txt
- kernel-vector-analysis.txt
- runtime-diagnostics-followup.txt
- switch-analysis-run-log.txt
- switch-complete-firmware-analysis.txt
- switch-runtime-diagnostics-20261130-091236.txt (download copy)
- switch-runtime-diagnostics-20261130-091839.txt (download copy)
- switch-runtime-diagnostics-20261130-093522.txt (download copy)

The two cache and kernel-follow-up files and repeated diagnostics are duplicated copies in the report's source index, not separate independent discoveries. The original report also records analysis limitations: direct-call edges only (indirect calls/jump tables unresolved), heuristic function-entry candidates, system-register references needing control-flow context, and no identified SVC dispatcher based solely on instruction-name searches.

## 2. Firmware-derived findings and correct integration layer

### 2.1 CPU cache topology and maintenance

Observed in the kernel disassembly and follow-up:
- Cache discovery reads `CLIDR_EL1` and `CCSIDR_EL1`; the cache-topology routine is reported at `0x69390`.
- The kernel reads `CTR_EL0`, performs a data clean operation (`DC CVAC`), then orders it with `DSB ISH`, invalidates instruction cache (`IC IALLU`), follows with `DSB ISH` and `ISB`.
- A cache-set/way sequence includes `DC CSW` and derives set/way geometry from cache identification registers.
- The report contains a zeroing/cache-topology investigation around `DC ZVA`; candidate routine `0x6b450` has multiple callers. Treat the address and callers as leads, not proof of a public API contract.

Integration:
- Preserve the *semantics* of guest CPU cache-maintenance services in the runtime/SVC implementation, with explicit address validation, range rounding, barriers, and guest/host visibility rules.
- Do not execute Horizon EL1 cache instructions from Android userspace or copy its privileged cache routines into Mesa.
- For guest memory shared with Vulkan, implement the required host-side Vulkan flush/invalidate and synchronization using Vulkan/KGSL-supported APIs. CPU cache maintenance and GPU cache coherency are different mechanisms.
- Do not invent cache-line sizes. Derive host properties from Android/ARM interfaces and guest-visible properties from the emulated guest contract.

### 2.2 Memory zeroing and allocation lifecycle

Observed:
- The report identifies a `DC ZVA`-related zeroing path around `0x6b450` with several direct callers.
- The runtime diagnostics report 4 KiB host pages and successful anonymous RW mapping, write, mprotect R/RW, RX mapping, and exact guest-VA mapping probes.
- The runtime's stated 5120 MiB accounting ceiling and 4096 MiB guest sub-budget are **application accounting values**, not kernel reservations or proof of available physical RAM.

Integration:
- Runtime guest allocations must be zero-initialized where the guest ABI requires it; zero-fill must be correct before guest visibility.
- Benchmark zeroing alternatives (normal memset/vectorized clear/host page discard where semantically valid) on the actual Android kernel. Never reproduce `DC ZVA` blindly or assume its block size/permissions.
- Keep memory accounting distinct from Android process RSS, Vulkan heap budget, KGSL allocations, and Peanuts Native's file-backed resource cache.
- No fixed 4 GiB/5 GiB allocation promise is implied by the diagnostics. Establish headroom from live Android and Vulkan measurements.

### 2.3 Address translation, TLB and barriers

Observed:
- The follow-up disassembly contains translation/cache maintenance instructions and barriers.
- The investigation tracks TTBR0 and TLB invalidation paths; the working notes identify candidate regions near `0x73d9c` and `0x73e0c`. These are reverse-engineering leads; confirm complete control flow and callers before assigning exact semantics.
- `DSB`, `ISB`, and translation maintenance must be interpreted as ordered sequences, not isolated opcode matches.

Integration:
- Keep guest virtual-to-physical translation, page-table permissions, mapping lifetime, and invalidation in the runtime's guest-MMU layer.
- Android host mappings remain controlled by `mmap`/`mprotect` and the Android kernel; never write guest TTBR/TLBI state into the host.
- Add tests for map/unmap/remap, permission transitions, stale translations, aliasing, and cross-thread visibility before enabling arbitrary guest execution.

### 2.4 Exception vectors, context and return paths

Observed:
- Vector investigation found writes to `VBAR_EL1` at `0x662bc` and `0x73dd8`.
- The extracted range `0x65000–0x65400` contains exception-related register save/restore sequences; the vector report lists 15 `ERET` instructions and no `ERETAA/ERETAB` matches.
- The report explicitly says the extracted instructions are original disassembly and interpretations need control-flow/caller verification.

Integration:
- Use the exception report as a reference for guest architectural state and exception categories, not as a drop-in Android signal handler or kernel vector table.
- Maintain a compile-time-checked AArch64 guest context layout and dedicated assembly entry/return trampoline. Keep Android-reserved registers and host state protected.
- Host signals are fault containment only; they are not substitutes for guest synchronous exceptions or Switch kernel exception semantics.
- Do not claim a complete context switch or general game execution until register/SIMD/FP/TLS state, stack, PC, flags, trap decoding, signal masks and return paths pass target-device tests.

### 2.5 SVC and system-service boundary

Observed:
- The report says an SVC dispatcher cannot be identified from instruction-name searches alone. Direct-call analysis is incomplete and indirect dispatch remains unresolved.
- The runtime diagnostics describe a controlled SVC rewrite experiment: instruction-only ranges are rewritten; unknown services return `-ENOSYS`; this is explicitly not a complete Switch kernel ABI.

Integration:
- Build a service catalogue from actual firmware control flow and documented guest ABI evidence. Keep unknown services fail-closed.
- Decode SVC instructions only in validated executable instruction ranges; never rewrite arbitrary bytes or all PT_LOAD data.
- Add per-service argument, result, error, memory-pointer and privilege validation. Do not guess handler IDs from nearby instructions.

### 2.6 Scheduler, priority and thread behaviour

Observed:
- The priority-analysis script parsed 118,622 instructions and recorded 4,249 direct calls and 668 heuristic prologue candidates. Those are analysis counts, not a recovered scheduler specification.
- Candidate function boundaries and direct-call relationships are explicitly heuristic/incomplete.

Integration:
- Keep the report's priority and call-graph leads in the runtime research backlog. Do not copy numeric priority values, scheduling policy, affinity or interrupt behaviour until the relevant data structures, call sites and dispatch paths are confirmed.
- Map guest scheduling to dedicated host worker threads with bounded work and explicit guest priority policy only after guest semantics are recovered.
- Test starvation, preemption, yield, wakeup, priority inversion and multi-thread memory visibility independently.

### 2.7 Firmware inventory and system components

Observed:
- Stage-one inventory and content metadata are included for firmware 23.5.0, including SystemProgram content metadata.
- The master report includes a Tegra210/Linux_for_Tegra TX1 boot-firmware redundancy report as comparative material.

Integration:
- Keep firmware inventory, title/content metadata, package relationships, boot-stage comparison and Tegra210 comparison as runtime/firmware-loader documentation.
- Do not treat Switch boot firmware as an Android GPU driver component. No boot chain, secure monitor, trust-zone, EL1/EL3, or hardware initialization code is to be installed or executed by this userspace driver.
- Only implement a component after its guest-facing interface and licensing/source provenance are established.

### 2.8 Filesystem and storage/cache semantics

Observed:
- Earlier report analysis identified NCM metadata cache, BIS cache invalidation (`InvalidateBisCache`), and `SaveDataType::Cache` as distinct concepts. Their full implementation semantics are not established by opcode searches alone.
- The report does not establish a complete internal filesystem cache policy or exact GPU cache policy.

Integration:
- Keep filesystem reads demand-driven: no whole-game preload. Preserve guest-visible cache invalidation and save-data cache semantics when the filesystem/service layer is implemented.
- Do not conflate NCM metadata caching, BIS cache invalidation, save-data cache, guest file-backed resource storage, Vulkan pipeline cache, shader cache, and GPU cache.
- The user's requested no-emulator-cache policy is a runtime policy choice; it does not authorize disabling Android page cache or removing correctness-required driver/OS caches.
- Any cache removal/disablement must be scoped to the runtime's own optional cache and proven not to violate guest API semantics.

### 2.9 GPU and Vulkan boundary

Observed:
- Device diagnostics identify Adreno 810, Vulkan 1.3.284, graphics and compute queues, and maximum 2D image dimension 16384.
- The report's Horizon cache instructions are CPU/kernel evidence; they do not specify Adreno 810 GMEM, UBWC, KGSL, or Turnip cache policy.

Integration:
- Driver-specific work must be based on Mesa's exact A810 device configuration, KGSL ioctl behaviour, Vulkan memory properties, synchronization, cache maintenance and repeatable device traces.
- Preserve Mesa GMEM/SYSMEM autotuning by default. Do not derive GMEM size, heap size, UBWC mode, or forced SYSMEM from Horizon CPU cache routines.
- Validate Vulkan host/guest resource visibility with explicit barriers, queue ownership and flush/invalidate operations as appropriate to the actual resource path.
- Keep Peanuts Native's NVN/resource/image cache outside the Turnip driver. The driver cannot directly change emulator file-backed memory management.

### 2.10 Runtime diagnostics and current implementation boundary

The 2026-11-30 diagnostics state:
- Device Nothing A059, Android 17 / SDK 37, arm64-v8a, 4 KiB host page size.
- Vulkan loader and Adreno 810 device are available; logical device and graphics/compute queues were created.
- ELF64/AArch64 validation, PT_LOAD mapping, RELATIVE RELA relocations, TLS preparation/allocation and a dedicated host worker were reported implemented.
- Controlled entry/trap experiments captured GPR/SIMD/FP/TLS and restored host state; synchronous fault handling and registered rewritten-SVC dispatch were present.
- Host mapping/protection and exact guest-VA RX smoke tests returned 42; TPIDR_EL0 and signal-trampoline probes passed.
- The controlled guest-yield probe returned InvalidTrap (run_status=3, trap_kind=4, signal=5); general Switch module/game execution remained disabled.

These are diagnostic report claims, not a fresh test performed by this branch. They establish a useful baseline and a known failed guest-yield path; do not silently promote the feature to production status.

## 3. Implementation order

1. **Evidence lock:** preserve the master report, hashes, firmware version, source-file inventory and all analysis limitations.
2. **Runtime correctness first:** fix the InvalidTrap cooperative-yield mismatch; add deterministic tests for context layout, register preservation, guest stack, PC/LR/PSTATE, SIMD/FP, TLS, signal mask and repeated yield/return.
3. **Guest memory/MMU:** page permissions, zero-fill, mapping lifecycle, guest VA translation, invalidation and host/guest visibility tests.
4. **CPU cache/SVC semantics:** recover full call paths and implement guest-visible cache/SVC behaviour in the runtime; never issue privileged Horizon instructions from Android userspace.
5. **Filesystem services:** implement demand reads, NCM/BIS/save-data semantics and cache invalidation only after service semantics are confirmed.
6. **Scheduler and exceptions:** recover data structures/control flow; implement guest scheduler and exception model separately from Android pthread scheduling and signals.
7. **Vulkan integration:** audit guest resource lifetime, Vulkan barriers, host cache operations, KGSL sync, BO allocation and A810 device configuration; keep Mesa defaults unless measurements justify a change.
8. **A810 tuning:** only measured, isolated changes with baseline/A-B tests, crash logs, frame-time percentiles, temperature and memory pressure evidence.
9. **Enablement gate:** no game/module execution until unit tests, CI, device diagnostics, homebrew tests and rollback criteria all pass.

## 4. Non-goals / unsafe transfers

- Do not port Horizon EL1 cache/TLB/vector instructions directly into Android userspace.
- Do not replace Android's kernel, bootloader, secure monitor or KGSL driver from this project.
- Do not infer Adreno GPU cache/GMEM/UBWC policy from Tegra CPU cache disassembly.
- Do not treat the 5120/4096 MiB application accounting ceilings as physical reservations.
- Do not enable arbitrary guest PC execution, broad SVC rewriting, speculative allocator caps or global Turnip debug flags.
- Do not add whole-game preloading or optional emulator asset/decompression/translated-code/shader caches contrary to the requested runtime policy. Correctness-required Vulkan/OS caches remain separate and must be evaluated on their own merits.

## 5. Validation and reporting rules

Every implementation change must cite:
- the source report and exact observed instruction/function/callers;
- confidence level (observed, inferred, or unresolved);
- owning layer (runtime, filesystem/service, Vulkan/Turnip, Android host);
- test added and expected failure mode;
- build/CI result and device result separately.

A passing compile or valid ADPKG ZIP is not evidence of correct graphics, absence of black screen, or game compatibility. Roll back to Peanuts Native's System driver on readiness failure, self-test failure, visual corruption, Vulkan device-lost, KGSL faults or instability.
