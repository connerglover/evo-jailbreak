---
title: Phase 1 memory and execution
sidebar_position: 3
---

# FlowCE Phase 1: memory map and archived-code execution

**Status (2026-11-26):** Direct execution from an archived Evo module passed
through the guest's SmartPad callback in the emulator with **131,062 bytes of
native Thumb code**. A 32,758-byte version passed the same validator. The
larger image is padding plus a far branch and a 22-byte callback, so this is
a **code-addressing and storage test**, not a FlowCE app or a usable heap
measurement. FlowCE's full code/data/heap/stack fit is still open. There is
no transferable physical package for this host-addressed probe; the later
Phase 2 small-image route has an [owner-reported hardware pass](hardware-results-2026-11-26.md).

## What the 7.1 firmware and emulator map

| Region | Address / size | Evidence and limit |
| --- | --- | --- |
| Nonsecure flash XIP | `0x00000000..0x00ffffff`, 16 MiB | The sibling emulator's [memory-map research](../../../ti84evo-emu/docs/hardware/memory-map.md) traces the OS 7.1 bundle and flash model. The CPU fetched the archived callback at `0x00fdffdc` in the guest trace. **16 MiB is the mapped size, not free Archive capacity.** |
| Secure flash alias | `0x10000000..0x10ffffff` | The same flash bytes under the secure alias; the probe used the nonsecure alias. |
| Nonsecure SRAM | `0x20000000..0x2017ffff`, 1.5 MiB in three 512 KiB banks | Emulator map and GDB dumps of all three banks. This is total SRAM, not allocatable app RAM. |
| Secure SRAM alias | `0x30000000..0x3017ffff` | Alias of the same banks; secure firmware has ownership of part of them. |
| LCD framebuffer | `0x20048000..0x2006d7ff`, 153,600 bytes | The emulated LCD controller points to a 240×320 RGB565 buffer. The existing graph demo uses an additional 320×240 RGB565 draw area at `0x2006d800..0x20092fff`; neither area is app heap. |
| Launcher and probe metadata | Table slot `0x200a75e0`; guarded 64 bytes at `0x2009c780..0x2009c7bf` | Firmware launcher-dispatch analysis plus guest GDB reads. The 64 bytes are **OS-owned candidate space, not a reservation**. The experiment restores them. |
| Earlier 4 KiB code arena | `0x200ab000..0x200abfff` | Used by `MODSHEL`/`FLOWDEMO`. The XIP experiment does not copy its large image there. Its zero guard is not proof of long-term safety. |

The OS 7.1 bundle places its secure image in flash
`0x000b0000..0x0018b4f3`, main nonsecure image in
`0x00380000..0x00613a99`, and auxiliary images through `0x0067495c`.
PS/ITS use areas around `0x00090000..0x000affff`; the mailbox is at
`0x00cf0000`. These addresses come from firmware placement and emulator
boot research, not an application allocation interface. A blank flash sector
or zeroed SRAM page cannot be treated as free memory.

## Guest experiment

The validator compiles [a far-branch callback](../../demo/flowce/xip_far_callback.S)
for Cortex-M33 Thumb and wraps its bytes as `CODE` in an archived `EVAPP5`
module. It transfers the module through the emulated guest's USB path, then
searches the resulting `EVOFLASH` image for the **unique full code sequence**.
It varies the metadata name until the actual `CODE` address is 4-byte
aligned. A separately sent Python program uses the known exploit to install
a guarded SmartPad record whose event pointer names that discovered flash
address. Python then exits. SmartPad's normal entry callback runs, its event
callback executes the archived code, and the probe chains to SmartPad's
original event handler. A second Python run restores the original record.

The 128 KiB run produced a 131,062-byte `.text` and a 131,265-byte `.8mp2`
carrier. The archived bytes began at `0x00fdffdc` and remained unchanged
after the Python installer transfer. The guest traced:

```text
N 00fdffdc: b.w 0xffffbc
N 00ffffbc: movw r2, #0xc798
N 00ffffc0: movt r2, #0x2009
N 00ffffc4: movs r3, #97
N 00ffffc6: str r3, [r2]
N 00ffffc8: movw r3, #0x43dd
N 00ffffcc: movt r3, #103
N 00ffffd0: bx r3
```

The SmartPad slot read `0x2009c7a0` during the hook, its event pointer read
`0x00fdffdd`, and marker `0x2009c798` became **97**. The normal SmartPad
[screen](evidence/xip-smartpad.png) appeared, with zero guest resets. The
[cleanup screen](evidence/xip-cleanup.png) showed `NATIVE 97`, restored the
slot to `0x00674390`, and cleared the record. A fresh emulator boot kept
the archived bytes while rebuilding the normal SmartPad slot; see the
[home screen](evidence/xip-cold.png). The validator asserts these values
rather than relying on screenshots alone.

The 32 KiB run executed 32,758 bytes at `0x00ff7fdc` and reached
`0x00ffffbc` through the same SmartPad path. The older Python 64 KiB
`MemoryError` used a **Python heap allocation**, while these probes execute
straight from archived flash. They measure different paths and do not
contradict each other.

## Measured storage and RAM observations

The [machine-readable memory inventory](evidence/xip-memory.json) contains
full 1.5 MiB GDB SRAM dumps per phase in the ignored run directory. For the
128 KiB run, 35 flash sectors differed from fresh provisioning: two PS/ITS
sectors and 33 sectors in `0x00fdf000..0x01000000` holding user data. That
is an **observed footprint**, not 12+ MiB of promised Archive capacity.
The complete 131,062-byte code sequence was present once in flash and in
none of the six sampled SRAM images (`listing`, `install`, `home`, `smartpad`,
`cleanup`, `cold`). From Python listing to SmartPad, dozens of SRAM pages
changed as the OS reused memory. A separate breakpoint probe observed
different process-stack pointers at idle and in the SmartPad callback; they
are points in different OS contexts, **not** a stack high-water measurement.

| Resource needed for full FlowCE | Measured here | Decision |
| --- | --- | --- |
| Code storage and fetch | At least 131,062 contiguous Thumb bytes fetched from Archive-backed XIP in one emulator state | Direct XIP is the **candidate code strategy**. FlowCE's 43 CE installer chunks total 2.8 MiB as uncompressed ZIP entries, which does not predict ARM size. |
| Initialized data and `.bss` | No app-owned sections allocated by this callback | Phase 2 must create a separately owned RAM arena and relocation scheme. |
| Heap | No app heap; host Giac's tiny sampled expressions peaked at 4,202, 1,788, and 2,755 tracked bytes after context setup | These Linux ASan measurements are **not** FlowCE's Evo peak. Measure representative CAS workloads and the actual ARM runtime later. |
| Stack | Callback uses the existing OS event stack; only sampled PSP values are known | No native-app stack budget or guard established. |
| Display | At least one 153,600-byte LCD buffer; existing graph demo writes another 153,600-byte area | Do not count these buffers as free RAM. Phase 4 must establish ownership and redraw behavior. |
| Persistent storage | 131,265-byte archived carrier survived fresh emulator boot | Package location can change on file operations; on-device location and capacity remain unmeasured. |

**Selected direction:** keep a small, reversible SmartPad entry stage and
execute position-independent code from archived flash, with separately
allocated RAM for mutable sections. Discover and validate the code's current
address at every install; never persist a raw archive pointer across file
changes or a loading-screen boot. If the final ARM image cannot fit or safely
relocate in Archive, bounded overlays remain the fallback. This is a design
choice for Phase 2 work, **not a declaration that full FlowCE fits**.

## Limits exposed by the negative probe

An initial 20-byte flash callback was placed at address `0x00fffcba`
(2 modulo 4). It contained PC-relative literal loads assembled for an
address 0 modulo 4. After three traced instructions the guest reset; the
literal address had shifted by two bytes. Replacing those loads with
`movw`/`movt` instructions executed normally from the same 2-mod-4 address.
The automated validator asks for 4-byte alignment to avoid that class of
placement mismatch. A full loader must either link for the actual address,
apply relocations, or enforce alignment and position-independent code.

The emulator's XIP model reads its shared NOR byte array directly. This test
does not establish physical instruction-cache behavior, flash execute
permissions, nor what happens if the OS compacts or overwrites an archived
variable while a hook points into it. The validator uses a **host flash-file
search** to discover `CODE`; there is no guest-side flash locator yet. The
OS-owned 64-byte launcher record is still an experimental candidate region.
No transferable hardware package is claimed for this XIP hook.

## Reproduce

With Python 3, Arm GNU, Rust/Cargo, sibling `../ti84evo-emu`, the supplied
OS bundle, and MPY v5 compiler:

```powershell
python -m venv .build/mpy-v5-env
.\.build\mpy-v5-env\Scripts\python.exe -m pip install mpy-cross==1.12
python demo/flowce/validate_xip_phase1.py
python demo/flowce/validate_xip_phase1.py --size-kib 32
```

Each run provisions fresh flash, sends its module and installer through guest
USB, verifies archive address/alignment and instruction trace, checks
SmartPad/cleanup, and tests a fresh emulator boot. It prints the ignored
`.build/flowce/xip-phase1-*/` evidence directory. For a RAM/flash inventory
after a run, use its printed path:

```powershell
python demo/flowce/measure_phase1_memory.py .build/flowce/xip-phase1-<run-id>
```

The inventory writes full RAM dumps and `ram-inventory.json` there. The
tracked JSON and screenshots above are representative results of the
128 KiB run. A separate 128 KiB hardware check remains pending because this
probe still relies on host-discovered flash placement. The later Phase 2
small-image installer discovers its own address and has an
[owner-reported hardware pass](hardware-results-2026-11-26.md); that does
not establish the 128 KiB probe's physical behavior.
