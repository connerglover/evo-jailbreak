---
title: PIC Newlib guest execution trial
sidebar_position: 29
---

# PIC Newlib guest execution trial

The full diagnostic FlowEVO image now runs with the PIC build of Newlib in
the emulator through a calculator-facing path: an Archive module carries the
native bytes, Python installs the SmartPad callback, and opening SmartPad
enters the native image. This is an **emulator diagnostic**, not a calculator
installer or a completed 1:1 port.

The linked image is 1,965,748 bytes. Its `.data` is still linked to a fixed
trial region at `0x20100000`; the startup copies that data from Archive before
setting `r9` to the data base. This run does not move the large data image or
apply its 7,760 dynamic relocations. The [image audit](pic-relocation-audit.md)
separately checks the relocation arithmetic offline. The callback stack,
framebuffer, heap, and scratch also use unowned trial addresses. The image
still has 30 placeholder platform services and four disabled Giac functions.

## Reproduce in the emulator

From the repository root with the pinned 7.1.0.4421 firmware bundle,
Arm GNU Toolchain, WSL, Python, and the sibling `ti84evo-emu` checkout:

```powershell
python demo/flowce/probe_phase3.py --scope all --jobs 4
python demo/flowce/probe_upstream_ui.py --all
python demo/flowce/probe_pic_compile.py --scope all --jobs 4
python demo/flowce/probe_pic_support.py
wsl --exec bash demo/flowce/build_pic_newlib_wsl.sh
$env:EVO_MAIN_PIC_TRIAL='1'
python demo/flowce/probe_phase3_guest.py --main-direct
Remove-Item Env:EVO_MAIN_PIC_TRIAL
```

The probe measures the Archive address, relinks to it, installs from Python,
and checks calculator-key arithmetic, the factor menu, symbolic output, and
graph pan, zoom, trace, and table. It requires zero emulator resets at each
stage. Its ignored `.build/flowce/giac-guest-<run-id>` directory contains
the linked ELF, binary, flash and save-state snapshots, native instruction
traces, screenshots, and `startup-summary.json` and `direct-summary.json`.
The linker also asserts that `evo_entry` is exactly at the measured Archive
byte address. The PIC image needs 16-byte Archive alignment for its normal
section alignment and embedded flash pointers; the carrier search enforces
that alignment.

## Observed result

The [committed run record](../../demo/flowce/evidence/flowevo-pic-guest.json)
contains image and firmware hashes and the verified stages. The emulator
traced upstream `main1()` and kept the SmartPad callback active without a
reset. Native FlowCE code returned `2`, `5`, and `10` for `1+1`, `2+3`, and
`(2+3)*2`; then it opened the factor menu, evaluated a symbolic expression,
and reached graph pan, zoom, trace, and table. The last graph stage still had
zero resets. These images were captured from the guest display:

![PIC Newlib arithmetic result](evidence/flowevo-pic-arithmetic.png)

![PIC Newlib graph](evidence/flowevo-pic-graph.png)

![PIC Newlib graph table](evidence/flowevo-pic-table.png)

This demonstrates the PIC rebuilt C library and upstream FlowCE main path
can run from a guest-delivered Archive image at one measured location in the
emulator. It does **not** demonstrate an OS-owned large data allocation,
relocation to a different RAM address, safe memory ownership during a long
session, a persistent launcher, hardware execution of this image, or full
FlowCE feature parity. The separate [32 KiB allocator probe](hardware-owned-arena-probe.md)
passed on the owner's calculator; it did not run this large image.

The later [OS allocated PIC data trial](pic-owned-data-trial.md) moved this
diagnostic's mutable image into a firmware-returned block and byte-checked
the runtime relocation against the ELF table in the emulator.
