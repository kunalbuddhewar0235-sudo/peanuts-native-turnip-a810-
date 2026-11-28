#!/usr/bin/env python3
"""Add low-overhead Turnip KGSL BO lifetime telemetry to a Mesa source tree.

This intentionally measures driver BOs only. It does not claim to measure
Peanuts Native guest images or infer staging lifetimes from allocation names.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply_memory_telemetry.py MESA_SOURCE_DIR")
root = Path(sys.argv[1])

def edit(rel, old, new, label, marker=None):
    p = root / rel
    if not p.is_file():
        raise SystemExit(f"ERROR: telemetry source missing: {rel}")
    s = p.read_text(encoding="utf-8")
    if new in s or (marker is not None and marker in s):
        print(f"ALREADY PATCHED: {label}")
        return
    n = s.count(old)
    if n != 1:
        raise SystemExit(f"ERROR: expected exactly one anchor for {label} in {rel}; found {n}")
    p.write_text(s.replace(old, new, 1), encoding="utf-8")
    print(f"PATCHED: {label}")

edit(
 "src/freedreno/vulkan/tu_device.h",
 "   /* Tracking of name -> size allocated for TU_DEBUG_BOS */\n   struct hash_table *bo_sizes;",
 "   /* Always-on KGSL BO telemetry; protected by bo_mutex. */\n   uint64_t bo_bytes_current;\n   uint64_t bo_bytes_peak;\n   uint64_t bo_alloc_failures;\n   uint64_t bo_telemetry_ops;\n\n   /* Tracking of name -> size allocated for TU_DEBUG_BOS */\n   struct hash_table *bo_sizes;",
 "per-device telemetry counters",
 "Always-on KGSL BO telemetry")

edit(
 "src/freedreno/vulkan/tu_device.h",
 "void\ntu_debug_bos_print_stats(struct tu_device *dev);",
 "void\ntu_debug_bos_print_stats(struct tu_device *dev);\nvoid\ntu_debug_bos_alloc_failed(struct tu_device *dev);\nvoid\ntu_debug_bos_finish(struct tu_device *dev);",
 "allocation failure and cleanup telemetry declarations",
 "tu_debug_bos_alloc_failed")

edit(
 "src/freedreno/vulkan/tu_device.cc",
 "struct tu_debug_bos_entry {\n   uint32_t count;\n   uint64_t size;\n   const char *name;\n};",
 "struct tu_debug_bos_entry {\n   uint32_t count;\n   uint64_t size;\n   uint64_t peak_size;\n   const char *name;\n};",
 "per-allocation-name high-water mark")

edit(
 "src/freedreno/vulkan/tu_device.cc",
 "   debug_bos->count++;\n   debug_bos->size += align(size, 4096);\n   mtx_unlock(&dev->bo_mutex);",
 "   debug_bos->count++;\n   debug_bos->size += align(size, 4096);\n   debug_bos->peak_size = MAX2(debug_bos->peak_size, debug_bos->size);\n   dev->bo_bytes_current += align(size, 4096);\n   dev->bo_bytes_peak = MAX2(dev->bo_bytes_peak, dev->bo_bytes_current);\n   bool report = (++dev->bo_telemetry_ops % 256) == 0;\n   mtx_unlock(&dev->bo_mutex);\n   /* Periodic snapshots help preserve evidence before abrupt process death. */\n   if (report)\n      tu_debug_bos_print_stats(dev);",
 "current and peak byte accounting")

edit(
 "src/freedreno/vulkan/tu_device.cc",
 "   debug_bos->count--;\n   debug_bos->size -= align(bo->size, 4096);\n   if (!debug_bos->count) {\n      _mesa_hash_table_remove(dev->bo_sizes, entry);\n      free((void *) debug_bos->name);\n      free(debug_bos);\n   }\n   mtx_unlock(&dev->bo_mutex);",
 "   assert(debug_bos->count > 0);\n   assert(debug_bos->size >= align(bo->size, 4096));\n   assert(dev->bo_bytes_current >= align(bo->size, 4096));\n   debug_bos->count--;\n   debug_bos->size -= align(bo->size, 4096);\n   dev->bo_bytes_current -= align(bo->size, 4096);\n   /* Keep zero-live entries until device teardown so their high-water marks\n    * remain available in the final report. */\n   bool report = (++dev->bo_telemetry_ops % 256) == 0;\n   mtx_unlock(&dev->bo_mutex);\n   if (report)\n      tu_debug_bos_print_stats(dev);",
 "preserve per-name peaks and decrement live bytes")

edit(
 "src/freedreno/vulkan/tu_device.cc",
 "      mesa_logi(\"%30s: %4d bos, %lld kb\\n\", debug_bos->name, debug_bos->count,\n                (long long) (debug_bos->size / 1024));",
 "      mesa_logi(\"%30s: %4d BOs, live %lld KiB, peak %lld KiB\\n\",\n                debug_bos->name, debug_bos->count,\n                (long long) (debug_bos->size / 1024),\n                (long long) (debug_bos->peak_size / 1024));",
 "per-name live and peak log")

edit(
 "src/freedreno/vulkan/tu_device.cc",
 "   mesa_logi(\"submitted %d bos (%d MB)\\n\", count, DIV_ROUND_UP(size, 1024));",
 "   mesa_logi(\"Turnip KGSL BO telemetry: live %llu KiB, peak %llu KiB, live BOs %u, allocation failures %llu\\n\",\n             (unsigned long long) (dev->bo_bytes_current / 1024),\n             (unsigned long long) (dev->bo_bytes_peak / 1024), count,\n             (unsigned long long) dev->bo_alloc_failures);\n   mesa_logi(\"Turnip KGSL BO total live-name sum: %u MB\\n\", DIV_ROUND_UP(size, 1024));",
 "aggregate BO telemetry summary",
 "Turnip KGSL BO telemetry:")

edit(
 "src/freedreno/vulkan/tu_device.cc",
 "void\ntu_debug_bos_print_stats(struct tu_device *dev)\n{",
 "void\ntu_debug_bos_alloc_failed(struct tu_device *dev)\n{\n   mtx_lock(&dev->bo_mutex);\n   dev->bo_alloc_failures++;\n   bool report = (++dev->bo_telemetry_ops % 256) == 0;\n   mtx_unlock(&dev->bo_mutex);\n   if (report)\n      tu_debug_bos_print_stats(dev);\n}\n\nvoid\ntu_debug_bos_print_stats(struct tu_device *dev)\n{",
 "allocation failure counter implementation",
 "tu_debug_bos_alloc_failed(struct tu_device *dev)")

edit(
 "src/freedreno/vulkan/tu_device.cc",
 "   if (TU_DEBUG(BOS))\n      device->bo_sizes = _mesa_hash_table_create(NULL, _mesa_hash_string, _mesa_key_string_equal);",
 "   /* Keep BO telemetry enabled in release builds; updates happen only at\n    * allocation/final-release boundaries and are serialized by bo_mutex. */\n   device->bo_sizes = _mesa_hash_table_create(NULL, _mesa_hash_string, _mesa_key_string_equal);",
 "always-on lightweight BO telemetry")



edit(
 "src/freedreno/vulkan/tu_knl.cc",
 "   if (result != VK_SUCCESS)\n      return result;\n\n   if ((mem_property & VK_MEMORY_PROPERTY_HOST_CACHED_BIT)",
 "   if (result != VK_SUCCESS) {\n      tu_debug_bos_alloc_failed(dev);\n      return result;\n   }\n\n   if ((mem_property & VK_MEMORY_PROPERTY_HOST_CACHED_BIT)",
 "count backend BO allocation failures")

edit(
 "src/freedreno/vulkan/tu_device.cc",
 "   util_dynarray_fini(&dyn);\n\n   mtx_unlock(&dev->bo_mutex);\n}\n\nvoid\ntu_dump_bo_init",
 "   util_dynarray_fini(&dyn);\n\n   mtx_unlock(&dev->bo_mutex);\n}\n\nvoid\ntu_debug_bos_finish(struct tu_device *dev)\n{\n   if (!dev->bo_sizes)\n      return;\n\n   hash_table_foreach(dev->bo_sizes, entry) {\n      struct tu_debug_bos_entry *debug_bos =\n         (struct tu_debug_bos_entry *) entry->data;\n      free((void *) debug_bos->name);\n      free(debug_bos);\n   }\n   _mesa_hash_table_destroy(dev->bo_sizes, NULL);\n   dev->bo_sizes = NULL;\n}\n\nvoid\ntu_dump_bo_init",
 "define telemetry cleanup after entry type")

edit(
 "src/freedreno/vulkan/tu_device.cc",
 "#ifdef HAVE_PERFETTO\n   tu_perfetto_destroy_state(&device->perfetto);\n#endif\n   tu_device_destroy_mutexes(device);\n   tu_drm_device_finish(device);",
 "#ifdef HAVE_PERFETTO\n   tu_perfetto_destroy_state(&device->perfetto);\n#endif\n   /* Device creation failed: release telemetry records before mutex teardown. */\n   tu_debug_bos_finish(device);\n   tu_device_destroy_mutexes(device);\n   tu_drm_device_finish(device);",
 "cleanup telemetry records on device-init failure")

edit(
 "src/freedreno/vulkan/tu_device.cc",
 "   util_sparse_array_finish(&device->bo_map);\n   tu_device_destroy_mutexes(device);\n\n   u_vector_finish(&device->zombie_vmas);",
 "   util_sparse_array_finish(&device->bo_map);\n   /* Normal device teardown: report after owned BO cleanup, while bo_mutex lives. */\n   tu_debug_bos_print_stats(device);\n   tu_device_destroy_mutexes(device);\n\n   u_vector_finish(&device->zombie_vmas);",
 "final telemetry snapshot on normal device teardown")

edit(
 "src/freedreno/vulkan/tu_device.cc",
 "   _mesa_hash_table_destroy(device->bo_sizes, NULL);",
 "   /* Release retained telemetry records after the final snapshot. */\n   tu_debug_bos_finish(device);",
 "free retained telemetry records")


# KGSL address-space and synchronization telemetry. These are operation
# counters/timings, not estimates of resident physical memory.
edit(
 "src/freedreno/vulkan/tu_device.h",
 "   uint64_t bo_telemetry_ops;\n",
 "   uint64_t bo_telemetry_ops;\n   uint64_t cpu_map_ops;\n   uint64_t cpu_unmap_ops;\n   uint64_t sparse_bind_ops;\n   uint64_t sparse_vma_free_ops;\n   uint64_t fence_wait_calls;\n   uint64_t fence_wait_ns_total;\n   uint64_t fence_wait_ns_max;\n",
 "mapping and synchronization counters")

edit(
 "src/freedreno/vulkan/tu_device.h",
 "void\ntu_debug_bos_alloc_failed(struct tu_device *dev);",
 "void\ntu_debug_bos_alloc_failed(struct tu_device *dev);\nvoid\ntu_debug_bos_map_event(struct tu_device *dev, bool cpu_map, bool mapped);\nvoid\ntu_debug_bos_sparse_event(struct tu_device *dev, bool bind);\nvoid\ntu_debug_bos_wait_event(struct tu_device *dev, uint64_t wait_ns);",
 "mapping and fence telemetry declarations")

edit(
 "src/freedreno/vulkan/tu_device.cc",
 "void\ntu_debug_bos_print_stats(struct tu_device *dev)\n{",
 "void\ntu_debug_bos_map_event(struct tu_device *dev, bool cpu_map, bool mapped)\n{\n   mtx_lock(&dev->bo_mutex);\n   if (cpu_map) {\n      if (mapped)\n         dev->cpu_map_ops++;\n      else\n         dev->cpu_unmap_ops++;\n   }\n   bool report = (++dev->bo_telemetry_ops % 256) == 0;\n   mtx_unlock(&dev->bo_mutex);\n   if (report)\n      tu_debug_bos_print_stats(dev);\n}\n\nvoid\ntu_debug_bos_sparse_event(struct tu_device *dev, bool bind)\n{\n   mtx_lock(&dev->bo_mutex);\n   if (bind)\n      dev->sparse_bind_ops++;\n   else\n      dev->sparse_vma_free_ops++;\n   bool report = (++dev->bo_telemetry_ops % 256) == 0;\n   mtx_unlock(&dev->bo_mutex);\n   if (report)\n      tu_debug_bos_print_stats(dev);\n}\n\nvoid\ntu_debug_bos_wait_event(struct tu_device *dev, uint64_t wait_ns)\n{\n   mtx_lock(&dev->bo_mutex);\n   dev->fence_wait_calls++;\n   dev->fence_wait_ns_total += wait_ns;\n   dev->fence_wait_ns_max = MAX2(dev->fence_wait_ns_max, wait_ns);\n   bool report = (++dev->bo_telemetry_ops % 256) == 0;\n   mtx_unlock(&dev->bo_mutex);\n   if (report)\n      tu_debug_bos_print_stats(dev);\n}\n\nvoid\ntu_debug_bos_print_stats(struct tu_device *dev)\n{",
 "mapping and synchronization telemetry implementation",
 "tu_debug_bos_map_event(struct tu_device *dev, bool cpu_map, bool mapped)")

edit(
 "src/freedreno/vulkan/tu_device.cc",
 "   mesa_logi(\"Turnip KGSL BO total live-name sum: %u MB\\n\", DIV_ROUND_UP(size, 1024));",
 "   mesa_logi(\"Turnip KGSL map ops: CPU map %llu, CPU unmap %llu, sparse bind %llu, sparse VMA free %llu\\n\",\n             (unsigned long long) dev->cpu_map_ops,\n             (unsigned long long) dev->cpu_unmap_ops,\n             (unsigned long long) dev->sparse_bind_ops,\n             (unsigned long long) dev->sparse_vma_free_ops);\n   mesa_logi(\"Turnip KGSL fence waits: %llu calls, total %llu us, max %llu us\\n\",\n             (unsigned long long) dev->fence_wait_calls,\n             (unsigned long long) (dev->fence_wait_ns_total / 1000),\n             (unsigned long long) (dev->fence_wait_ns_max / 1000));\n   mesa_logi(\"submitted %d bos (%d MB)\\n\", count, DIV_ROUND_UP(size, 1024));",
 "mapping and fence wait report",
 "Turnip KGSL map ops:")

edit(
 "src/freedreno/vulkan/tu_knl_kgsl.cc",
 "   bo->map = map;\n   bo->iova = (uint64_t)map;",
 "   bo->map = map;\n   tu_debug_bos_map_event(dev, true, true);\n   bo->iova = (uint64_t)map;",
 "count replayable CPU mappings")

edit(
 "src/freedreno/vulkan/tu_knl_kgsl.cc",
 "   if (ret) {\n      return vk_errorf(dev, VK_ERROR_OUT_OF_DEVICE_MEMORY,\n                       \"GPUMEM_BIND_RANGES failed (%s)\", strerror(errno));\n   }\n\n   return VK_SUCCESS;\n}\n\nstatic uint32_t\nkgsl_align_flag",
 "   if (ret) {\n      return vk_errorf(dev, VK_ERROR_OUT_OF_DEVICE_MEMORY,\n                       \"GPUMEM_BIND_RANGES failed (%s)\", strerror(errno));\n   }\n\n   tu_debug_bos_sparse_event(dev, true);\n   return VK_SUCCESS;\n}\n\nstatic uint32_t\nkgsl_align_flag",
 "count successful sparse GPU VA binds")

edit(
 "src/freedreno/vulkan/tu_knl_kgsl.cc",
 "   bo->map = map;\n   TU_RMV(bo_map, dev, bo);",
 "   bo->map = map;\n   tu_debug_bos_map_event(dev, true, true);\n   TU_RMV(bo_map, dev, bo);",
 "count ordinary CPU mappings")

edit(
 "src/freedreno/vulkan/tu_knl_kgsl.cc",
 "   if (bo->map) {\n      TU_RMV(bo_unmap, dev, bo);\n      munmap(bo->map, bo->size);",
 "   if (bo->map) {\n      TU_RMV(bo_unmap, dev, bo);\n      tu_debug_bos_map_event(dev, true, false);\n      munmap(bo->map, bo->size);",
 "count CPU unmaps")

edit(
 "src/freedreno/vulkan/tu_knl_kgsl.cc",
 "   safe_ioctl(dev->physical_device->local_fd, IOCTL_KGSL_GPUOBJ_FREE, &req);\n}",
 "   tu_debug_bos_sparse_event(dev, false);\n   safe_ioctl(dev->physical_device->local_fd, IOCTL_KGSL_GPUOBJ_FREE, &req);\n}",
 "count sparse VMA frees")

edit(
 "src/freedreno/vulkan/tu_knl_kgsl.cc",
 "   uint64_t abs_timeout_ns = os_time_get_nano() + timeout_ns;\n\n   return wait_timestamp_safe(queue->device->fd, queue->msm_queue_id,\n                              fence, abs_timeout_ns);",
 "   uint64_t start_ns = os_time_get_nano();\n   uint64_t abs_timeout_ns = start_ns + timeout_ns;\n   VkResult result = wait_timestamp_safe(queue->device->fd, queue->msm_queue_id,\n                                         fence, abs_timeout_ns);\n   tu_debug_bos_wait_event(queue->device, os_time_get_nano() - start_ns);\n   return result;",
 "measure KGSL queue fence wait duration")

print("Telemetry patch applied. This reports named Turnip BOs only; it does not measure total KGSL residency, staging-only memory, or Peanuts Native guest image-cache memory.")
