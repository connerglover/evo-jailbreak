---
title: OS allocated PIC data trial
sidebar_position: 30
---

# OS allocated PIC data trial

This emulator diagnostic moves FlowEVO's initialized data and `.bss` into a
block returned by the TI-84 Evo OS allocator **after Python exits**. The
SmartPad callback copies the data from Archive, applies RAM pointer
relocations, sets `r9` to the returned data address, and enters upstream
FlowCE `main1()`. The native image arrives through the same guest-facing
Archive, Python, and SmartPad route as the earlier trial.

The first relocation attempt reset during a Giac constructor. Its compiler
had emitted PC-relative references to local `.bss` objects even though it
used `-fPIC -msingle-pic-base`. [GCC's ARM option reference](https://gcc.gnu.org/onlinedocs/gcc/ARM-Options.html)
states that text-relative data addressing is enabled by default for this
target. The working variant adds `-mno-pic-data-is-text-relative` to all 192
upstream source units, the platform shims, and the locally rebuilt Newlib.
An object inspection found zero `R_ARM_REL32` references to `.data` or `.bss`
in the rebuilt source and support objects.

## Reproduce

Use the pinned OS 7.1.0.4421 bundle, Arm GNU Toolchain 14.2.1, Python, WSL,
and sibling `ti84evo-emu` checkout. From the repository root:

```powershell
python demo/flowce/probe_phase3.py --scope all --jobs 4
python demo/flowce/probe_upstream_ui.py --all
python demo/flowce/probe_pic_compile.py --scope all --jobs 4 --nontext-data
python demo/flowce/probe_pic_support.py --nontext-data
wsl --exec bash demo/flowce/build_pic_newlib_wsl.sh --nontext-data
$env:EVO_MAIN_PIC_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_DATA_TRIAL='1'
python demo/flowce/probe_phase3_guest.py --main-direct
Remove-Item Env:EVO_MAIN_PIC_OWNED_DATA_TRIAL
Remove-Item Env:EVO_MAIN_PIC_TRIAL
```

The printed `.build/flowce/giac-guest-<run-id>` directory contains the
matching prelaunch flash and Home state, ELF, Archive image, traces,
screenshots, and `startup-summary.json` and `direct-summary.json`. Check
the bytes in the OS block against an independent relocation of the linked
ELF:

```powershell
python demo/flowce/validate_pic_owned_data.py `
  .build/flowce/giac-guest-<run-id>
```

This validator relaunches from the saved Home state, stops before
`evo_app_main`, reads `r9` and the OS handle, and compares every initialized
RAM byte with a separate application of the ELF relocation table. It writes
`pic-owned-verify.json`, a GDB transcript, and the captured RAM bytes in
the ignored run directory. It also checks the full guest run's results and
zero-reset stage reports. The [committed record](../../demo/flowce/evidence/flowevo-pic-owned-data.json)
contains hashes for the firmware bundle, native image, and both rebuilt
Newlib archives.

## Observed result

| Check | Emulator result |
| --- | --- |
| Linked data base | `0x20100000` |
| OS-returned data base | `0x200f21f0` |
| OS handle | `0x2017d124`, first word matched the data base |
| Mutable image | 77,016 initialized bytes plus 19,608 bytes of `.bss` |
| Relocations | 12,079 records inspected; 4,243 RAM pointers adjusted and byte-matched |
| Entry | Upstream `main1()` traced through SmartPad |
| Visible checks | Arithmetic, factor menu, symbolic result, graph pan/zoom/trace/table |
| Resets | Zero in 15 guest stages and the entry-breakpoint replay |

The byte comparison covers the initialized image before `evo_app_main`
changes it. Three flash-resident words refer to the **linked** RAM bounds
inside the loader itself; they are metadata for computing the new address,
not live references to the old data. The validator rejects any other
flash-to-RAM relocation site.

![Arithmetic running with OS allocated PIC data](evidence/flowevo-owned-data-arithmetic.png)

![Graph running with OS allocated PIC data](evidence/flowevo-owned-data-graph.png)

## Remaining limits

The full PIC image remains **emulator-only**. The owner's physical calculator
passed a separate **32 KiB** category 0 allocation/release test and the
[bounded 96,624-byte calculator probe](hardware-owned-arena-96k-probe.md):
`NATIVE 42`, usual SmartPad, `NATIVE 91`, usual SmartPad. It has not run the
large image.
The OS handle can move under other conditions, and this trial has not proved
a lock or long-session stability.
The callback stack, indexed framebuffer, heap, and scratch still use fixed
unowned addresses. Code still requires an exact measured Archive address;
30 platform services are placeholders and four Giac functions remain
disabled. This image must not be installed as a hardware FlowEVO release.
Full 1:1 parity, safe Quit/release, cold-boot recovery, and hardware memory
ownership remain open.
