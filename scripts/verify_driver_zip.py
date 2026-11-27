#!/usr/bin/env python3
"""Strict structural validator for Android Driver Package (ADPKG) ZIPs.
This checks package structure and ELF ABI, not whether the driver runs on a phone.
"""
import json
import re
import struct
import sys
import zipfile

if len(sys.argv) != 2:
    raise SystemExit("usage: verify_driver_zip.py DRIVER.zip")
path = sys.argv[1]
required = {"schemaVersion", "name", "author", "packageVersion", "vendor", "driverVersion", "minApi"}

try:
    with zipfile.ZipFile(path) as z:
        bad = z.testzip()
        if bad:
            raise SystemExit(f"INVALID: ZIP CRC failure in {bad}")
        names = z.namelist()
        if len(names) != len(set(names)):
            raise SystemExit("INVALID: duplicate ZIP entries")
        if "meta.json" not in names:
            raise SystemExit("INVALID: meta.json must be at ZIP root")
        meta = json.loads(z.read("meta.json"))
        if not isinstance(meta, dict):
            raise SystemExit("INVALID: meta.json root must be an object")
        missing = sorted(required - meta.keys())
        if missing:
            raise SystemExit("INVALID: missing metadata fields: " + ", ".join(missing))
        if type(meta["schemaVersion"]) not in (int, float) or meta["schemaVersion"] != 1:
            raise SystemExit("INVALID: schemaVersion must be numeric 1")
        if meta["vendor"] not in ("Mesa", "Qualcomm"):
            raise SystemExit("INVALID: vendor must be Mesa or Qualcomm")
        for key in ("name", "author", "packageVersion", "driverVersion"):
            if not isinstance(meta[key], str) or not meta[key].strip():
                raise SystemExit(f"INVALID: {key} must be a non-empty string")
        if "description" in meta and not isinstance(meta["description"], str):
            raise SystemExit("INVALID: description must be a string when present")
        if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9._+-]+)?", meta["driverVersion"]):
            raise SystemExit("INVALID: driverVersion must be numeric dotted version, e.g. 26.3.0-devel")
        if type(meta["minApi"]) is not int or meta["minApi"] < 1:
            raise SystemExit("INVALID: minApi must be a positive integer")
        lib = meta.get("libraryName")
        if not isinstance(lib, str) or not lib or "/" in lib or "\\" in lib or not lib.endswith(".so"):
            raise SystemExit("INVALID: libraryName must be a root-level .so filename")
        expected = {"meta.json", lib}
        if set(names) != expected:
            raise SystemExit(f"INVALID: ZIP root entries must be exactly {sorted(expected)}; got {sorted(names)}")
        elf = z.read(lib)
        if len(elf) < 256 * 1024:
            raise SystemExit(f"INVALID: {lib} is implausibly small ({len(elf)} bytes); refusing stub/test ELF")
        if elf[:4] != b"\x7fELF":
            raise SystemExit(f"INVALID: {lib} is not ELF")
        if elf[4] != 2 or elf[5] != 1:
            raise SystemExit("INVALID: driver must be ELF64 little-endian")
        e_type, e_machine = struct.unpack_from("<HH", elf, 16)
        if e_type != 3:
            raise SystemExit("INVALID: driver must be ET_DYN shared object")
        if e_machine != 183:
            raise SystemExit("INVALID: driver must target AArch64 (EM_AARCH64)")
except zipfile.BadZipFile as e:
    raise SystemExit(f"INVALID: unreadable ZIP: {e}")
except json.JSONDecodeError as e:
    raise SystemExit(f"INVALID: malformed meta.json: {e}")

print(f"VALID ADPKG STRUCTURE: {path}")
print(f"Driver: {meta['name']} | version: {meta['driverVersion']} | min API: {meta['minApi']}")
print(f"Library: {lib} | ELF64 little-endian AArch64 ET_DYN | {len(elf)} bytes")
print("NOTE: this does not prove Vulkan feature support, dependency resolution, device loading, or game compatibility.")
