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

def edit(rel, old, new, label):
    p = root / rel
    if not p.is_file():
        raise SystemExit(f"ERROR: telemetry source missing: {rel}")
    s = p.read_text(encoding="utf-8")
    if new in s:
        print(f"ALREADY PATCHED: {label}")
        return
    n = s.count(old)
    if n != 1:
        raise SystemExit(f"ERROR: expected exactly one anchor for {label} in {rel}; found {n}")
    p.write_text(s.replace(old, new, 1), encoding="utf-8")
    print(f"PATCHED: {label}")

edit(
 "src/freedreno/vulkan/tu_device.h",
 "   uint64_t bo_alloc_failures;\n\n   /* Tracking of name -> size allocated for TU_DEBUG_BOS */",
 "   uint64_t bo_alloc_failures;\n   /* Successful KGSL sparse bind requests; cumulative, not live residency. */\n   uint64_t sparse_bind_count;\n   uint64_t sparse_bind_bytes;\n\n   /* Tracking of name -> size allocated for TU_DEBUG_BOS */",
 "sparse bind telemetry counters")

edit(
 "src/freedreno/vulkan/tu_device.h",
 "void\ntu_debug_bos_alloc_failed(struct tu_device *dev);",
 "void\ntu_debug_bos_alloc_failed(struct tu_device *dev);\nvoid\ntu_debug_sparse_bind(struct tu_device *dev, uint64_t size);",
 "sparse bind telemetry declaration")

edit(
 "src/freedreno/vulkan/tu_device.cc",
 "void\ntu_debug_bos_print_stats(struct tu_device *dev)\n{",
 "void\ntu_debug_sparse_bind(struct tu_device *dev, uint64_t size)\n{\n   mtx_lock(&dev->bo_mutex);\n   dev->sparse_bind_count++;\n   dev->sparse_bind_bytes += size;\n   mtx_unlock(&dev->bo_mutex);\n}\n\nvoid\ntu_debug_bos_print_stats(struct tu_device *dev)\n{",
 "sparse bind telemetry implementation")

edit(
 "src/freedreno/vulkan/tu_device.cc",
 "   mesa_logi(\"Turnip KGSL BO total live-name sum: %u MB\\n\", DIV_ROUND_UP(size, 1024));",
 "   mesa_logi(\"Turnip KGSL BO total live-name sum: %u MB\\n\", DIV_ROUND_UP(size, 1024));\n   mesa_logi(\"Turnip KGSL sparse binds: %llu requests, %llu KiB cumulative mapped range\\n\",\n             (unsigned long long) dev->sparse_bind_count,\n             (unsigned long long) (dev->sparse_bind_bytes / 1024));",
 "sparse bind telemetry summary")

edit(
 "src/freedreno/vulkan/tu_knl_kgsl.cc",
 "   if (ret) {\n      return vk_errorf(dev, VK_ERROR_OUT_OF_DEVICE_MEMORY,\n                       \"GPUMEM_BIND_RANGES failed (%s)\", strerror(errno));\n   }\n\n   return VK_SUCCESS;",
 "   if (ret) {\n      return vk_errorf(dev, VK_ERROR_OUT_OF_DEVICE_MEMORY,\n                       \"GPUMEM_BIND_RANGES failed (%s)\", strerror(errno));\n   }\n\n   tu_debug_sparse_bind(dev, range.length);\n   return VK_SUCCESS;",
 "count successful sparse GPU virtual-address bind ranges")

edit(
 "src/freedreno/vulkan/tu_device.h",
 "   /* Tracking of name -> size allocated for TU_DEBUG_BOS */\n   struct hash_table *bo_sizes;",
 "   /* Always-on KGSL BO telemetry; protected by bo_mutex. */\n   uint64_t bo_bytes_current;\n   uint64_t bo_bytes_peak;\n   uint64_t bo_alloc_failures;\n\n   /* Tracking of name -> size allocated for TU_DEBUG_BOS */\n   struct hash_table *bo_sizes;",
 "per-device telemetry counters")

edit(
 "src/freedreno/vulkan/tu_device.h",
 "void\ntu_debug_bos_print_stats(struct tu_device *dev);",
 "void\ntu_debug_bos_print_stats(struct tu_device *dev);\nvoid\ntu_debug_bos_alloc_failed(struct tu_device *dev);\nvoid\ntu_debug_bos_finish(struct tu_device *dev);",
 "allocation failure and cleanup telemetry declarations")

edit(
 "src/freedreno/vulkan/tu_device.cc",
 "struct tu_debug_bos_entry {\n   uint32_t count;\n   uint64_t size;\n   const char *name;\n};",
 "struct tu_debug_bos_entry {\n   uint32_t count;\n   uint64_t size;\n   uint64_t peak_size;\n   const char *name;\n};",
 "per-allocation-name high-water mark")

edit(
 "src/freedreno/vulkan/tu_device.cc",
 "   debug_bos->count++;\n   debug_bos->size += align(size, 4096);\n   mtx_unlock(&dev->bo_mutex);",
 "   debug_bos->count++;\n   debug_bos->size += align(size, 4096);\n   debug_bos->peak_size = MAX2(debug_bos->peak_size, debug_bos->size);\n   dev->bo_bytes_current += align(size, 4096);\n   dev->bo_bytes_peak = MAX2(dev->bo_bytes_peak, dev->bo_bytes_current);\n   mtx_unlock(&dev->bo_mutex);",
 "current and peak byte accounting")

edit(
 "src/freedreno/vulkan/tu_device.cc",
 "   debug_bos->count--;\n   debug_bos->size -= align(bo->size, 4096);\n   if (!debug_bos->count) {\n      _mesa_hash_table_remove(dev->bo_sizes, entry);\n      free((void *) debug_bos->name);\n      free(debug_bos);\n   }\n   mtx_unlock(&dev->bo_mutex);",
 "   assert(debug_bos->count > 0);\n   assert(debug_bos->size >= align(bo->size, 4096));\n   assert(dev->bo_bytes_current >= align(bo->size, 4096));\n   debug_bos->count--;\n   debug_bos->size -= align(bo->size, 4096);\n   dev->bo_bytes_current -= align(bo->size, 4096);\n   /* Keep zero-live entries until device teardown so their high-water marks\n    * remain available in the final report. */\n   mtx_unlock(&dev->bo_mutex);",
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
 "aggregate BO telemetry summary")

edit(
 "src/freedreno/vulkan/tu_device.cc",
 "void\ntu_debug_bos_print_stats(struct tu_device *dev)\n{",
 "void\ntu_debug_bos_alloc_failed(struct tu_device *dev)\n{\n   mtx_lock(&dev->bo_mutex);\n   dev->bo_alloc_failures++;\n   mtx_unlock(&dev->bo_mutex);\n}\n\nvoid\ntu_debug_bos_print_stats(struct tu_device *dev)\n{",
 "allocation failure counter implementation")

edit(
 "src/freedreno/vulkan/tu_device.cc",
 "   if (TU_DEBUG(BOS))\n      device->bo_sizes = _mesa_hash_table_create(NULL, _mesa_hash_string, _mesa_key_string_equal);",
 "   /* Keep BO telemetry enabled in release builds; updates happen only at\n    * allocation/final-release boundaries and are serialized by bo_mutex. */\n   device->bo_sizes = _mesa_hash_table_create(NULL, _mesa_hash_string, _mesa_key_string_equal);",
 "always-on lightweight BO telemetry")

edit(
 "src/freedreno/vulkan/tu_device.cc",
 "   tu_memory_trace_finish(device);\n\n   if (FD_RD_DUMP(ENABLE))",
 "   /* Report before teardown while all live BO names and peak counters exist. */\n   tu_debug_bos_print_stats(device);\n\n   tu_memory_trace_finish(device);\n\n   if (FD_RD_DUMP(ENABLE))",
 "device teardown telemetry report")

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
 "   _mesa_hash_table_destroy(device->bo_sizes, NULL);",
 "   tu_debug_bos_finish(device);",
 "call telemetry cleanup at device teardown")

print("Telemetry patch applied. This reports named Turnip BOs only; it does not measure total KGSL residency, staging-only memory, or Peanuts Native guest image-cache memory.")
