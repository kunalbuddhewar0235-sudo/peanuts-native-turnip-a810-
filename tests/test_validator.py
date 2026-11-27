#!/usr/bin/env python3
"""Create a synthetic ELF fixture to test the package validator only."""
import json, pathlib, struct, subprocess, sys, tempfile, zipfile
root = pathlib.Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as td:
    td = pathlib.Path(td)
    elf = bytearray(300 * 1024)
    elf[:4] = b"\x7fELF"
    elf[4] = 2  # ELFCLASS64
    elf[5] = 1  # little endian
    struct.pack_into("<HH", elf, 16, 3, 183)  # ET_DYN, EM_AARCH64
    meta = {"schemaVersion":1,"name":"Synthetic validator fixture","description":"Not a usable GPU driver","author":"test","packageVersion":"1","vendor":"Mesa","driverVersion":"26.3.0-devel","minApi":33,"libraryName":"libvulkan_freedreno.so"}
    zpath = td / "fixture.zip"
    with zipfile.ZipFile(zpath, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("meta.json", json.dumps(meta))
        z.writestr(meta["libraryName"], elf)
    subprocess.run([sys.executable, str(root / "scripts/verify_driver_zip.py"), str(zpath)], check=True)
print("Validator fixture test passed (synthetic ELF only; not a GPU driver).")
