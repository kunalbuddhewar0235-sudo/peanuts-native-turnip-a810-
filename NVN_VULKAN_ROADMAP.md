# Adreno 810 Vulkan + NVN compatibility roadmap

Status: planning branch only. No driver code or Peanuts Native NVN implementation has been changed by this document.

Target device: Nothing Phone 3a, Snapdragon 7s Gen 3 / Adreno 810, 8 GB RAM.

## Keep the layers separate

Peanuts Native is a native compatibility layer. The game's NVN calls are handled by Peanuts Native's NVN implementation and replayed through its Android Vulkan backend. Turnip is the host Vulkan driver. NVN is not an API that can be added to `libvulkan_freedreno.so` by enabling a Mesa option.

The intended pipeline is:

```
Switch game
  -> Peanuts Native NVN implementation
  -> Peanuts Native NVN-to-Vulkan replay/backend
  -> Android Vulkan loader
  -> Mesa Turnip / Freedreno KGSL
  -> Adreno 810
```

## Compatibility requirements

- Keep the Vulkan driver target compatible with Peanuts Native's documented Vulkan 1.3 requirement. A Vulkan 1.0-only driver is not a viable target for the documented app requirements; do not lower the API version merely to claim Vulkan 1.0 support.
- The Turnip package remains a Vulkan ICD package. It does not provide OpenGL 4.5/4.6 or OpenGL ES 3.2 through the Peanuts Native GPU-driver importer.
- OpenGL and OpenGL ES would require a separate EGL/Gallium integration and an application path that actually consumes those APIs. They are outside this ADPKG package's scope.
- NVN compatibility work belongs in Peanuts Native's NVN implementation / Android Vulkan backend, not in Mesa Turnip. It requires source-level changes, shader translation/replay validation, and app builds.

## Evidence-based development sequence

1. Establish the baseline on the phone using the System Vulkan driver: run Peanuts Native Readiness check and Graphics self-test; record GPU name, Vulkan API version, driver name, and complete log.
2. Test the custom Turnip driver only after the package passes structural validation. Confirm the game log says the custom driver really loaded; a selected driver that fails to load may silently fall back to System.
3. Validate the NVN path separately using Peanuts Native's own test points:
   - first NVN device API call (`[nvn] device API`)
   - NVN initialization summary (`[nvn] init`)
   - repeated NVN frame execution (`[nvn] frame`)
   - first present and Graphics self-test PASS
4. For Luigi's Mansion 3, capture a reproducible scene and log; distinguish NVN translation/replay failures from Vulkan driver faults, Android memory pressure, and app termination.
5. Change one layer at a time. Do not combine a Mesa driver update, NVN backend changes, memory-manager changes, and graphics settings in a single test.

## Acceptance criteria

- Peanuts Native readiness reports Vulkan 1.3 or later and the intended driver.
- Graphics self-test passes without visual corruption.
- The game reaches its first NVN frame and present.
- Repeated scene tests do not show Vulkan validation/device-lost faults, KGSL faults, or Android low-memory termination.
- Any claimed OpenGL/GLES capability is tested through a real EGL/Gallium application path; it must not be inferred from a Vulkan ZIP.

## Known limitations and safety

- This branch is a roadmap only; it does not implement NVN features or alter Mesa.
- Successful compilation and ELF/ZIP validation do not prove runtime compatibility.
- The user's prior A810 custom-driver test showed visual glitches and crashes. Keep System available and roll back immediately if readiness or the graphics self-test fails.
- Peanuts Native's published device requirements currently specify Snapdragon/Adreno with Vulkan 1.3 and 12 GB RAM or more. The user's 8 GB phone is below that documented RAM baseline, so memory-related game failures may persist independently of driver changes.
