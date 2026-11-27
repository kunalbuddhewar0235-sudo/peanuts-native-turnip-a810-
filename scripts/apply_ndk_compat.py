#!/usr/bin/env python3
"""Apply narrowly-scoped, idempotent NDK r29+ Mesa Android source fixes."""
from pathlib import Path
import re
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply_ndk_compat.py MESA_SOURCE_DIR")
root = Path(sys.argv[1])

# Keep edits aligned with the community Android Mesa builder recipes. Report
# each state so an upstream source change cannot silently look successful.
def replace_once(path: Path, pattern: str, replacement: str, already: str, label: str, flags=0):
    if not path.is_file():
        raise SystemExit(f"ERROR: expected source file missing: {path}")
    data = path.read_text(encoding="utf-8")
    if re.search(pattern, data, flags):
        changed, count = re.subn(pattern, replacement, data, flags=flags)
        path.write_text(changed, encoding="utf-8")
        print(f"PATCHED: {label} ({count} replacement(s))")
    elif already in data:
        print(f"ALREADY PATCHED: {label}")
    else:
        raise SystemExit(f"ERROR: expected pattern for {label} not found in {path}; source changed, review manually")

replace_once(
    root / "include/android_stub/cutils/native_handle.h",
    r"typedef\s+const\s+native_handle_t\s*\*\s*buffer_handle_t\s*;",
    "typedef void* buffer_handle_t;",
    "typedef void* buffer_handle_t;",
    "buffer_handle_t typedef",
)
replace_once(
    root / "src/util/u_gralloc/u_gralloc_fallback.c",
    r",\s*hnd->handle",
    ", (void *)hnd->handle",
    ", (void *)hnd->handle",
    "u_gralloc handle void cast",
)
replace_once(
    root / "src/vulkan/runtime/vk_android.c",
    r"([A-Za-z_][A-Za-z0-9_]*)->handle->",
    r"((const native_handle_t *)\1->handle)->",
    "((const native_handle_t *)",
    "vk_android native handle cast",
)

meson = root / "meson.build"
if meson.is_file():
    text = meson.read_text(encoding="utf-8")
    if "-Werror=gnu-empty-initializer" in text:
        meson.write_text(text.replace("-Werror=gnu-empty-initializer", ""), encoding="utf-8")
        print("PATCHED: removed NDK/Clang gnu-empty-initializer Werror flag")
    else:
        print("UNCHANGED: no gnu-empty-initializer Werror flag")
