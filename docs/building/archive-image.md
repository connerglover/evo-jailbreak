---
title: Archive-backed ARM image (experimental)
sidebar_position: 3
---

# Build an archive-backed ARM image

The Phase 2 prototype builds a C++ callback in `demo/flowce/phase2_sample.cc`
and a small native installer in `demo/flowce/phase2_loader.c`. It targets
the supplied Evo OS **7.1.0.4421** only. The host compiler produces two
archived `.8mp2` modules and one Python launcher; the Python file only enters
the native loader. The ARM code, static data, constructor, allocator, and
SmartPad callback run as guest native instructions.

## Build and inspect

From the repository root:

```powershell
python demo/flowce/build_phase2.py
Get-Content .build/flowce/phase2/manifest.json
```

Requires `arm-none-eabi-gcc`, `arm-none-eabi-g++`, `arm-none-eabi-objcopy`,
`arm-none-eabi-nm`, Python, and the MPY v5 compiler installed at the default
path shown by `python demo/flowce/build_phase2.py --help`. Override it with
`--mpy-cross`. The generated files are:

| File | Guest role |
| --- | --- |
| `EV2CODE.8mp2` | Four staggered copies of the same Thumb code, allowing one 4-byte-aligned XIP entry regardless of the byte-string's flash alignment. |
| `EV2DATA.8mp2` | Four staggered copies of the versioned 64-byte header and initialized data. |
| `EV2LOAD.py` | Enters the native scanner/installer and prints `NATIVE 42` on install, `NATIVE 95` on removal, or `NATIVE 0` on rejection. |
| `manifest.json` | Host SHA-256 values, layout, and relocation offsets for audit. It is not loaded by the calculator. |

The prototype's `EVO2` version-1 header is little-endian:

| Offset | `u32` field |
| ---: | --- |
| 0 | `EVO2` magic |
| 4 | Format version `1` |
| 8, 12 | Code length and FNV-1a checksum |
| 16, 20 | Initialized data length and zeroed `.bss` length |
| 24 | Static constructor offset in code |
| 28, 32 | RAM relocation offset and code target offset |
| 36 | Initialized data FNV-1a checksum |
| 40 | First word of code for fast flash search |
| 44 | Required OS build `4421` |
| 48 | Total header plus data bytes |
| 52–63 | Reserved zero bytes |

The guest scans nonsecure mapped flash `0x00680000..0x00ffffff` at aligned
addresses, validates the unique data part and the unique code copy, and checks
that its 4 KiB candidate SRAM arena and 64-byte candidate launcher record are
zero. It copies `.data`, clears `.bss`, applies one RAM-to-code Thumb relocation,
calls one constructor, then installs a guarded SmartPad callback. The callback
switches to an arena stack and tail-calls SmartPad's original event handler.
Running `EV2LOAD` again checks ownership, restores the original slot, and
zeros the record and arena.

The Phase 6 palette image required a larger initialized data section. The
prototype now accepts up to **1,024 bytes** of `.data`, while retaining its
4 KiB arena and **3,000-byte** combined `.data`/`.bss` limit. The builder
checks the combined limit, and the guest loader checks both limits before
installation. This capacity change does not make the arena an OS-approved
allocation or add general relocation support.

This is a **prototype ABI**, not a general app package yet. It supports one
code section, one data section, one constructor, one relocation, and no assets.
FNV-1a detects accidental corruption but is not a cryptographic signature.
The fixed SRAM arena and firmware addresses are candidates, not OS-provided
allocations. Do not use it to port arbitrary CE binaries. The full runtime
service table and asset/section format remain Phase 2 work.

The [Phase 4 service sample](../flowce/phase-4.md) reuses this format with
PC-relative read-only tables in its service object and mutable text in fixed
SRAM. The loader still does not relocate arbitrary pointers into flash.

## Emulator validation

```powershell
python demo/flowce/validate_phase2.py
```

The validator provisions a fresh emulated calculator, sends both modules
through guest USB, runs `EV2LOAD`, opens SmartPad, checks the native trace and
RAM state, removes the hook, then provisions another fresh guest and sends a
corrupted code digest to confirm rejection before installation. It writes
screenshots, guest reports, states, and `summary.json` under
`.build/flowce/phase2-*`.

## Pending physical check

When the calculator is available, transfer `EV2CODE.8mp2`, `EV2DATA.8mp2`,
and `EV2LOAD.py` in that order using TI Connect Evo. Run `EV2LOAD` in Python:
expect `NATIVE 42`. Exit Python, open SmartPad and exit it normally, then run
`EV2LOAD` again: expect `NATIVE 95`. On hardware, the sample marker is not
visible, so the pair of return values only checks install/removal; a visible
sample and a memory/trace check are needed to confirm every C++ behavior.
Long-off retention and physical XIP behavior are still untested.
