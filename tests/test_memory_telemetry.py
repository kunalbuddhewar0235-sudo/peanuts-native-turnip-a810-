#!/usr/bin/env python3
"""Exercise Turnip telemetry source edits against controlled Mesa fixtures."""
from pathlib import Path
import subprocess
import sys
import tempfile

repo = Path(__file__).resolve().parents[1]
patcher = repo / "scripts/apply_memory_telemetry.py"

fixtures = {
    "src/freedreno/vulkan/tu_device.h": """   /* Tracking of name -> size allocated for TU_DEBUG_BOS */
   struct hash_table *bo_sizes;
void
tu_debug_bos_print_stats(struct tu_device *dev);
""",
    "src/freedreno/vulkan/tu_device.cc": """struct tu_debug_bos_entry {
   uint32_t count;
   uint64_t size;
   const char *name;
};
   debug_bos->count++;
   debug_bos->size += align(size, 4096);
   mtx_unlock(&dev->bo_mutex);
   debug_bos->count--;
   debug_bos->size -= align(bo->size, 4096);
   if (!debug_bos->count) {
      _mesa_hash_table_remove(dev->bo_sizes, entry);
      free((void *) debug_bos->name);
      free(debug_bos);
   }
   mtx_unlock(&dev->bo_mutex);
      mesa_logi("%30s: %4d bos, %lld kb\\n", debug_bos->name, debug_bos->count,
                (long long) (debug_bos->size / 1024));
   mesa_logi("submitted %d bos (%d MB)\\n", count, DIV_ROUND_UP(size, 1024));
void
tu_debug_bos_print_stats(struct tu_device *dev)
{
   if (likely(!dev->bo_sizes))
      return;
   util_dynarray_fini(&dyn);

   mtx_unlock(&dev->bo_mutex);
}

void
tu_dump_bo_init
   if (TU_DEBUG(BOS))
      device->bo_sizes = _mesa_hash_table_create(NULL, _mesa_hash_string, _mesa_key_string_equal);
   tu_memory_trace_finish(device);

   if (FD_RD_DUMP(ENABLE))
   util_sparse_array_finish(&device->bo_map);
   tu_device_destroy_mutexes(device);

   u_vector_finish(&device->zombie_vmas);
   _mesa_hash_table_destroy(device->bo_sizes, NULL);
#ifdef HAVE_PERFETTO
   tu_perfetto_destroy_state(&device->perfetto);
#endif
   tu_device_destroy_mutexes(device);
   tu_drm_device_finish(device);
""",
    "src/freedreno/vulkan/tu_knl.cc": """   if (result != VK_SUCCESS)
      return result;

   if ((mem_property & VK_MEMORY_PROPERTY_HOST_CACHED_BIT)
""",
    "src/freedreno/vulkan/tu_knl_kgsl.cc": """   bo->map = map;
   bo->iova = (uint64_t)map;
   bo->map = map;
   TU_RMV(bo_map, dev, bo);
   ret = safe_ioctl(dev->physical_device->local_fd,
                    IOCTL_KGSL_GPUMEM_BIND_RANGES, &req);
   if (ret) {
      return vk_errorf(dev, VK_ERROR_OUT_OF_DEVICE_MEMORY,
                       "GPUMEM_BIND_RANGES failed (%s)", strerror(errno));
   }

   return VK_SUCCESS;
}

static uint32_t
kgsl_align_flag
   if (bo->map) {
      TU_RMV(bo_unmap, dev, bo);
      munmap(bo->map, bo->size);
   }
   safe_ioctl(dev->physical_device->local_fd, IOCTL_KGSL_GPUOBJ_FREE, &req);
}
   uint64_t abs_timeout_ns = os_time_get_nano() + timeout_ns;

   return wait_timestamp_safe(queue->device->fd, queue->msm_queue_id,
                              fence, abs_timeout_ns);
""",
}

with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp)
    for rel, data in fixtures.items():
        path = src / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data, encoding="utf-8")

    command = [sys.executable, str(patcher), str(src)]
    subprocess.run(command, check=True)
    snapshots = {
        rel: (src / rel).read_text(encoding="utf-8")
        for rel in fixtures
    }
    subprocess.run(command, check=True)
    for rel, before in snapshots.items():
        after = (src / rel).read_text(encoding="utf-8")
        assert after == before, f"patcher is not idempotent for {rel}"

    device_cc = snapshots["src/freedreno/vulkan/tu_device.cc"]
    assert "bo_bytes_peak" in device_cc
    assert "bo_telemetry_ops" in device_cc
    assert "tu_debug_bos_map_event" in device_cc
    assert "dev->cpu_unmap_ops++;" in device_cc
    assert "dev->cpu_map_ops++;" in device_cc
    assert "tu_debug_bos_sparse_event" in device_cc
    assert "tu_debug_bos_wait_event" in device_cc
    kgsl_cc = snapshots["src/freedreno/vulkan/tu_knl_kgsl.cc"]
    assert "tu_debug_bos_sparse_event(dev, true);" in kgsl_cc
    assert "tu_debug_bos_sparse_event(dev, false);" in kgsl_cc
    assert "tu_debug_bos_map_event(dev, true, false);" in kgsl_cc
    assert "tu_debug_bos_wait_event(queue->device" in kgsl_cc
    assert "% 256" in device_cc
    assert "peak_size" in device_cc
    assert "free((void *) debug_bos->name);" in device_cc
    assert "free(debug_bos);" in device_cc
    assert "void\ntu_debug_bos_finish(struct tu_device *dev)" in device_cc
    assert "hash_table_foreach(dev->bo_sizes, entry)" in device_cc
    assert device_cc.count("tu_debug_bos_finish(device);") == 2
    assert "Normal device teardown: report after owned BO cleanup" in device_cc
    assert "util_sparse_array_finish(&device->bo_map);" in device_cc
    assert device_cc.index("tu_debug_bos_print_stats(device);") < device_cc.index("tu_device_destroy_mutexes(device);")

    # Fail closed if an expected upstream anchor is missing.
    bad = src / "bad"
    for rel, data in fixtures.items():
        path = bad / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data.replace("struct hash_table *bo_sizes;", "struct hash_table *renamed;"), encoding="utf-8")
    failed = subprocess.run(
        [sys.executable, str(patcher), str(bad)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
    )
    assert failed.returncode != 0, "patcher must reject unexpected upstream source"

print("Turnip telemetry patch fixture tests passed (not a full Mesa compile).")
