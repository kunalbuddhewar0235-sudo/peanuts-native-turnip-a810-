# Firmware 23.5.0 reverse-engineering integration plan

Status: source-to-project integration specification; **not a claim that every item below is implemented**.
Source: user's consolidated `switch-firmware-complete-reverse-engineering.txt/.json`, firmware 23.5.0, 26 collected reports (30 November 2026).
Target: Nothing A059 / Snapdragon 7s Gen 3 / Adreno 810 / Android 17 (SDK 37).
Repository: A810 Mesa Turnip KGSL driver. Peanuts Native runtime is a separate codebase.

## Ground rules

1. Preserve the existing known-good build path as the baseline. All experiments stay on this branch until CI, package validation, and device tests pass.
2. Do not port Horizon kernel instructions, privileged registers, page tables, scheduler code, or Tegra/Nintendo driver ioctls into Android userspace.
3. Do not infer a GPU cache policy from CPU cache-maintenance code. Keep CPU D-cache/I-cache, GPU cache/coherency, filesystem caches, guest resource caches, and Turnip BO reuse as separate systems.
4. No speculative fixed memory caps, eager whole-game preload, or blanket cache flushes. Use measured lifetimes and documented synchronization.
5. The report contains heuristic/provisional reverse-engineering results. Where the call graph, relocation mapping, indirect calls, dispatcher, or ownership is unresolved, keep the result labelled as a lead, not a proven implementation fact.
6. A clean build or structurally valid ADPKG is not proof of Vulkan startup, rendering correctness, stability, or game compatibility.

## Findings inventory and project mapping

### A. CPU cache topology and cache maintenance

**Report evidence**
- Kernel cache discovery routine candidate at 0x69390 reads CLIDR_EL1 and walks cache-level/type information.
- Other kernel analysis records CTR_EL0, DC CVAC, DSB ISH, IC IALLU, DSB ISH, and ISB in a maintenance sequence (including the 0x6780 region).
- Cache dispatch candidates and call sites are included in cache-function-context.txt. The report also includes a DC ZVA instruction inventory.

**Meaning / limits**
- This is CPU-side cache discovery and maintenance evidence. It is not evidence of Adreno GPU cache line sizes, GMEM behaviour, or a Switch GPU eviction algorithm.
- The exact SVC dispatch semantics and all callers still require complete control-flow/ABI confirmation.

**Integration**
- Runtime: preserve guest CPU cache-maintenance service semantics only after identifying the exact service IDs, arguments, address validation, range rounding, and required barriers.
- Android userspace: use supported compiler/runtime/OS primitives; do not execute privileged DC/IC operations or access EL1-only registers.
- Turnip: rely on Vulkan memory dependencies, KGSL sync/fence interfaces, and Mesa's established cache/coherency paths. Do not add CPU cache flushes to fix GPU coherency without evidence.
- Tests: aligned/unaligned ranges, zero length, overflow, invalid guest ranges, producer-consumer ordering, executable-code publication, and cross-thread visibility.

### B. Memory zeroing and cache-line topology

**Report evidence**
- Candidate routine at 0x6b450 and a call path around 0x6b424; DC ZVA instructions appear in the 0x6b5xx region.
- Related report enumerates CLIDR-derived topology and zeroing call sites.

**Integration**
- Treat as a Horizon kernel memory-initialization path, not an instruction sequence to copy into Android.
- Runtime should implement guest zero-fill semantics with safe Android mappings/memset or supported allocation primitives, preserving zeroed-page guarantees and guard/permission transitions.
- Measure zero-fill cost and page-fault cost separately. Do not issue DC ZVA directly unless the host ABI and CPU feature contract explicitly permit it and a benchmark proves value.
- Turnip BO initialization must follow Vulkan/Mesa requirements; never assume newly allocated/imported GPU memory is zeroed unless the API/driver guarantees it.
- Tests: allocation zero guarantee, partial-page boundaries, reuse-after-free, guard pages, large allocation latency, and no data disclosure across guest allocations.

### C. Translation tables, address spaces, and TLB

**Report evidence**
- The master report records TTBR0-related code around 0x73d9c and TLBI-related code around 0x73e0c, plus DSB/ISB barriers.
- These are kernel virtual-memory/address-space mechanisms.

**Integration**
- Do not write TTBR0_EL1, execute TLBI, or attempt to own the Android process page tables from an app.
- Guest VA management remains a software model over Android mmap/mmap-like mappings and mprotect; keep guest address validity separate from host pointers.
- Preserve page granularity and permission semantics, and invalidate only runtime-maintained software translation caches if present.
- GPU VA mapping is separate: use KGSL/Mesa's supported map/unmap interfaces and obey completion fences before unmapping/freeing.
- Tests: exact guest VA reservations, collisions, unmap/re-map, protection transitions, page alignment, overflow, stale guest pointers, and GPU fence-before-free.

### D. Kernel exception vectors, faults, and interrupt paths

**Report evidence**
- The master report contains kernel-vector analysis logs, exception extraction, and a deeper exception analysis.
- It contains exception/vector disassembly leads, but heuristic prologue detection and unresolved indirect control flow limit certainty.

**Integration**
- Runtime: use the vector report as a checklist for classifying guest synchronous exceptions, IRQ/FIQ, and SError; do not transplant Horizon vector tables into an Android process.
- Guest faults must be translated into deterministic runtime exits or guest-visible exception state only where the guest ABI is known. Host SIGSEGV/SIGBUS/SIGILL/SIGFPE must remain safely contained on the dedicated worker/signal stack.
- Keep host signal handling async-signal-safe; defer logging, allocation, and service dispatch to normal thread context.
- Driver: GPU faults/device-lost conditions are handled through Vulkan/KGSL paths, not by installing competing process signal handlers.
- Tests: fault classes, nested faults, signal-mask restoration, alternate-stack exhaustion, worker teardown, and no corruption of host TLS/register state.

### E. Scheduler, thread priority, affinity, and synchronization

**Report evidence**
- The master report includes kernel-priority-analysis.txt, run logs, and related kernel follow-up material. Findings must be cross-checked against actual control flow and the runtime's host scheduling constraints.

**Integration**
- Runtime: model guest priority and affinity as guest scheduling metadata. Map only through supported Android scheduling APIs and within app permissions; do not assume Horizon priority numbers equal Linux nice values or Android scheduler classes.
- Keep the guest worker responsive without starving Android UI, Binder, audio, or GPU driver threads. No real-time priority escalation by default.
- Use explicit ownership, condition variables/futex-like primitives where appropriate, and well-defined shutdown/join semantics.
- Turnip: avoid changing host thread priorities in a way that can starve KGSL submission/fence processing.
- Tests: contention, frame pacing, audio underrun, UI responsiveness, priority inversion, worker cancellation, and thermal throttling.

### F. Guest CPU execution, ABI, TLS, and SVC boundary

**Report/runtime diagnostics**
- Runtime diagnostics report AArch64 ELF64 validation, PT_LOAD mapping, RELATIVE RELA relocations, TLS template preparation/allocation, dedicated worker pthread, controlled trap entry, GPR/SIMD/FP/TLS capture, host-state restoration, and fault containment.
- They also explicitly state this is not a general arbitrary-PC Switch context switch or complete Switch kernel ABI. A controlled cooperative-yield probe did not return the expected Yielded status; general game/module execution remains disabled.
- Android x18 is reserved for the private host frame in the current trampoline design; x16 is scratch at entry. Preserve this host ABI contract.

**Integration**
- Keep native AArch64 execution limited to verified ABI-compatible code and explicit trap boundaries. Do not claim full Switch native execution from ELF mapping success.
- SVC rewriting must remain instruction-aware and range-limited; never rewrite arbitrary data or blindly patch PT_LOAD bytes.
- Unknown services must fail safely; real Horizon service handlers need individually researched request/response layouts and handle semantics.
- Required next gates: fix cooperative-yield mismatch; test register layout/offset static assertions; preserve callee/caller-saved state; verify SIMD/FP, TPIDR_EL0/TLS, stack alignment, signal return; then homebrew test before game modules.
- This is runtime work, not Turnip driver work.

### G. Filesystem, storage, content metadata, and cache observations

**Report evidence**
- The master report includes firmware stage-1 inventory, filesystem module investigation, FS disassembly/string references, NCM metadata and BIS cache findings, SaveDataType::Cache references, and an InvalidateBisCache reference.
- The report itself states FS module virtual load address/relocation mapping still needs verification; string matches and prologue patterns are leads, not confirmed function labels.
- It does not establish every internal filesystem caching policy or a complete GPU cache policy.

**Integration**
- Runtime: demand-read only; avoid whole-game preload and duplicate emulator-side file/decompressed-asset caches unless a measured correctness requirement demands one.
- Keep filesystem metadata/index state, BIS/cache invalidation, save-data cache semantics, and ordinary file page caching distinct. Preserve guest-visible invalidation behaviour when exact service semantics are confirmed.
- Prefer bounded streaming reads and explicit short-lived buffers; do not retain duplicate copies of large assets.
- Turnip must not own guest filesystem caches. Keep shader/pipeline caching policy separate from guest file caching; no blanket claim that firmware proves such caches are absent.
- Tests: random/sequential reads, short reads, invalidation, mount/unmount, save-data consistency, file replacement, memory pressure, and cold/warm I/O measurements.

### H. Memory budgets, resource ownership, and diagnostic accounting

**Report evidence**
- Runtime diagnostics report an accounting ceiling of 5120 MiB and guest sub-budget of 4096 MiB, explicitly application accounting only—not a kernel RAM reservation.
- Diagnostic snapshots identify Adreno 810, Vulkan 1.3.284, graphics/compute queues, and 16384 maximum 2D image dimension.
- These are observations of that diagnostic environment, not guaranteed OS/GPU limits for all sessions.

**Integration**
- Runtime: treat these values as configurable accounting ceilings, not promises of physically available RAM. Include Android process pressure and other app allocations.
- Track guest committed/resident bytes by category, not only one total. Distinguish reserved VA, committed host pages, file-backed pages, guest image resources, and imported GPU memory.
- Turnip: measure BO allocation/final-free, import/export, CPU map/unmap, GPU map/unmap, sparse bind/free, and fence wait separately. Deduplicate imported dma-bufs before estimating physical memory.
- Do not change pool sizes or caps until measurements show a bottleneck. Use peak/live counters and allocation-failure counts.

### I. GPU resources, GPU VA, coherency, fences, and A810-specific behaviour

**Report boundary**
- Horizon CPU/kernel disassembly cannot reveal proprietary Tegra NVN cache/eviction policy by itself. Switch GPU memory interfaces and proprietary driver policies are not fully resolved in this report.
- Target diagnostics confirm Adreno 810 Vulkan availability, but do not prove a particular Turnip build is correct or performant.

**Integration**
- Keep Horizon guest resource semantics in Peanuts Native and host BO/VM/fence mechanics in Turnip.
- Audit BO lifetime from create/import through every submission and final release. Never free or reuse a resource still referenced by in-flight GPU work.
- Validate KGSL sync/timeline behaviour, cache maintenance, import ownership, map lifetime, and device-loss handling against the actual Android kernel/driver.
- A810 GMEM/tile configuration, bandwidth, compression, and sysmem choices must be measured on device; do not infer them from Horizon CPU cache analysis.
- Test no-black-screen startup, clear/present, textures, render targets, compute, long-running scenes, suspend/resume, and thermal steady state.

### J. Exception/scheduler/runtime diagnostics and known blockers

The diagnostic reports establish that several host-side probes pass (RW/RX mappings, host RX smoke test, worker TPIDR_EL0 capture, signal alternate stack/host TLS, exact guest VA mapping and RX execution), while the cooperative guest yield probe is not yet passing. This means the project must not enable general game execution. Preserve this distinction in README/release metadata and test reports.

## Ordered implementation gates

| Gate | Work | Owner | Pass condition |
|---|---|---|---|
| 0 | Preserve current baseline and record exact Mesa commit/build hashes | Driver repo | Reproducible baseline package |
| 1 | Add/validate BO lifetime + import/map/fence telemetry | Turnip/KGSL | Counters reconcile; no behaviour change |
| 2 | Audit KGSL coherency and fence-before-free | Turnip/KGSL | No premature reuse/free; stress tests pass |
| 3 | A810 GMEM/tile/memory tuning with A/B tests | Turnip | Measurable improvement; no visual corruption |
| 4 | Implement guest memory zeroing, VA and cache SVC semantics | Peanuts Native | Unit tests and host ABI checks pass |
| 5 | Resolve guest exception and cooperative context-switch path | Peanuts Native | Cooperative yield/fault tests pass |
| 6 | Implement validated SVC/service subset and filesystem semantics | Peanuts Native | Service-specific tests and homebrew pass |
| 7 | Add bounded demand I/O and guest resource accounting/eviction | Peanuts Native | Memory and I/O tests pass |
| 8 | End-to-end game testing | Both repos | No black screen, crashes, corruption; sustained stability |

No gate is considered passed by documentation alone.

## Explicitly not implemented by this document

- No Horizon kernel is ported or replaced.
- No privileged kernel cache/TLB/vector/scheduler instruction is executed by the Android app.
- No new guest SVC handler, full guest context switch, filesystem implementation, or GPU cache algorithm is added.
- No A810 GMEM, tiling, compression, or cache policy is changed here.
- No device-tested APK/ADPKG is produced by this document.
- Existing experimental BO telemetry patches still require source-revision build/CI and device validation before being treated as trusted instrumentation.

## Source coverage checklist

The 26-report master bundle's categories are all represented above: cache-function context; kernel follow-up; runtime diagnostics at multiple timestamps; Tegra boot-firmware comparison/inventory; firmware stage-1 inventory; zeroing/cache topology; kernel exception extraction/deep analysis; kernel priority analysis/run log; kernel vector analysis/log; filesystem module analysis; and consolidated Switch runtime report. Repeated diagnostic snapshots are treated as repeated observations, not independent proof of new firmware behaviour.
