# Static ARMv6 Recompiler

[![Ko-fi](https://img.shields.io/badge/Ko--fi-Noxious-434B56?logo=kofi&logoColor=FF5E5B)](https://ko-fi.com/noxiousdev)

[Français](README.fr.md)

Prototype source for lifting a narrow synthetic ARMv6/Thumb Mach-O object through Ghidra raw P-code to LLVM IR, and compiling that IR ahead of time for Android AArch64. This public repository contains the standalone synthetic recompiler prototype. For the project overview and release scope, see [NitroKart3D-Recomp](https://github.com/NoxiousGit/NitroKart3D-Recomp). It contains no game, translated game code, APK, assets or third-party binaries.

## Contents

- `macho_imports.py`: classic fixed-address ARMv6 Mach-O executable metadata and import reader; not a general linker.
- `macho_arm_br24.py`: restricted fixed-layout ARM-to-ARM BR24 object relocation. Unsupported forms are rejected.
- `ExportFixturePcode.java`, `lower.py`: synthetic Ghidra exporter and P-code-to-LLVM generator. `lower.py` contains static control flow, optional indexed dispatch and optional memory optimizations. Instruction support is bounded by its checks and tests.
- `emit_aarch64_llvm.py`, `relax_aarch64_branches.py`: optional LLVM AArch64 emission and branch relaxation; their particular path is not covered by the fixture test below.
- `fixture.s`, `reference.py`, `driver.c`, `Build-Fixture.ps1`, `Test-Host.ps1`, `test_host.py`, `Run-Galaxy.ps1`: synthetic input, Unicorn oracle, native state transport, build and differential validation. `driver.c` is a test harness, not a complete compatibility runtime.
- `validate_indexed_dispatch.py`, `validate_readonly_index.py`: validators for suitable pairs of LLVM IR modules; see their command-line help.

## Reproduce on Windows

Requirements: Python 3.10+, Unicorn 2.1.4 installed in the active Python environment, JDK compatible with Ghidra 12.2, Ghidra 12.2, Android NDK r29. Dependencies are external, not included. Supply local paths:

```powershell
$ndk = 'C:/path/to/android-ndk-r29'
$ghidra = 'C:/path/to/ghidra_12.2_PUBLIC'
python -m pip install unicorn==2.1.4
./Build-Fixture.ps1 -NdkRoot $ndk -GhidraRoot $ghidra
./Build-Fixture.ps1 -Alternate -NdkRoot $ndk -GhidraRoot $ghidra
./Build-Fixture.ps1 -Relocated -NdkRoot $ndk -GhidraRoot $ghidra
./Test-Host.ps1 -NdkRoot $ndk
```

Each build assembles the synthetic Mach-O, exports raw P-code, emits LLVM IR, cross-compiles an Android ARM64 executable and produces an independent ARM1176 oracle. The default build also checks that an unresolved BR24 is rejected. `-Relocated` resolves a supported local BR24 before export. `Test-Host.ps1` generates ordinary and indexed shared-return variants, compiles them to Windows x64 DLLs and compares every register, selected flags and 64 memory bytes against Unicorn for 3,172 cases per variant. It also tests four invalid targets/memory accesses. The output directory is ignored by Git. The Windows tests execute x64 translations; Android ARM64 compilation alone does not execute Android code.

Optionally, with a connected Galaxy S23+ and functioning ADB, run `./Run-Galaxy.ps1`, then with `-Alternate` and `-Relocated`. These run the built ARM64 fixture and compare its output to the Windows oracle. They do not install an APK or touch game data. Device results are separate from Windows results.

## Scope and limitations

The fixture exporter is deliberately specific to the supplied synthetic assembly layout, not arbitrary Mach-O executables. The generic lowering API needs an independently established instruction map, control-flow targets, memory layout and ABI bindings. The classic image reader, BR24 handler, IR optimizer, indexed dispatch and branch relaxer do not provide a complete linker or production toolchain. Floating point, instructions, calls, system services and edge cases outside the tested fixture are not established. `Run-Galaxy.ps1` currently targets a Galaxy S23+ specifically.

Game-specific range lists, imports, entry points, translated output, runtime glue, graphics/audio services and Android launcher remain private. Their extraction into independent reusable code, third-party provenance and independent functional validation remain unfinished. This repository is consequently a usable synthetic prototype, not the complete game port or a complete compatibility runtime. See `VALIDATION.md` and `THIRD_PARTY_NOTICES.md`.

## Extracted reusable components

`runtime/guest_free_list.h` adapts the original project free-list helper. It merges adjacent released spans and reuses a best-fit span; the upper-region boundary is supplied by the caller. The caller must validate ownership, non-overlap, alignment, allocation sizes and list invariants before releasing memory: this is not a complete allocator or an untrusted-input API. It contains no platform bindings.

`launcher/android/.../DocumentAccess.java` extracts the project launcher's Android document-picker intent and persisted-read-grant check. It does not extract archives, verify content, store URIs, start a game, or provide an application UI. The caller must handle the result, persist any granted permission and verify content independently. The private launcher and compatibility services remain coupled to the game and are not provided.

On Windows, with an Android SDK platform `android.jar`, an NDK r29 and a JDK on PATH:

```powershell
./Test-Components.ps1 -NdkRoot $ndk -AndroidJar 'C:/path/to/platforms/android-34/android.jar'
```

This builds and executes a freestanding x64 free-list test and compiles the Android helper against the SDK. It does not run the Android helper on a device. To check only the synthetic cross-compilation without installing Unicorn or rerunning differential tests, pass `-SkipOracle` to `Build-Fixture.ps1`; `Test-Host.ps1` requires the generated oracle and is the differential test.

## Support the project

[Ko-fi donations](https://ko-fi.com/noxiousdev) help fund development and maintenance. Donations are optional. Access to the project is the same for everyone, and donations do not include proprietary content.
