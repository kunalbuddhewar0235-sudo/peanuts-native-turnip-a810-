#!/usr/bin/env python3
"""Exercise NDK source edits against controlled Mesa-like fixtures."""
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp)
    files = {
        "include/android_stub/cutils/native_handle.h": "typedef const native_handle_t* buffer_handle_t;\n",
        "src/util/u_gralloc/u_gralloc_fallback.c": "call(a, hnd->handle);\n",
        "src/vulkan/runtime/vk_android.c": "x = native_buffer->handle->data;\n",
        "meson.build": "-Werror=gnu-empty-initializer\n",
    }
    for rel, content in files.items():
        p = src / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    cmd = [sys.executable, str(root / "scripts/apply_ndk_compat.py"), str(src)]
    subprocess.run(cmd, check=True)
    subprocess.run(cmd, check=True)  # must be idempotent
    assert "typedef void* buffer_handle_t;" in (src / "include/android_stub/cutils/native_handle.h").read_text()
    assert "(void *)hnd->handle" in (src / "src/util/u_gralloc/u_gralloc_fallback.c").read_text()
    assert "((const native_handle_t *)native_buffer->handle)->" in (src / "src/vulkan/runtime/vk_android.c").read_text()
    assert "-Werror=gnu-empty-initializer" not in (src / "meson.build").read_text()
print("NDK compatibility patch fixture test passed (not a full Mesa compile).")
