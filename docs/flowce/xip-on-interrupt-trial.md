---
title: ON interrupt and cancellation trial
sidebar_position: 46
---

# ON interrupt and cancellation trial

FlowCE's Giac cancellation hook expects the UI to report ON while a calculation
is running. On the Evo, the normal keypad rows used by FlowEVO do not report
ON. The OS handles it through IRQ 0 and a firmware callback. The opt-in
FlowEVO trial installs a callback at `0x200102b4`, counts ON presses in native
code, and chains the original callback at `0x0015f121`. Its busy-calculation
hook consumes the counter and asks Giac to cancel.

**This is an emulator diagnostic, not a physical calculator release.** The
callback addresses and allocator descriptor layout apply only to the supplied
OS 7.1.0.4421 bundle. The full image, long calculations, and callback
replacement have not been tested on hardware.

## Firmware and execution evidence

The supplied firmware's keypad path and the emulator's IRQ behavior identify
the callback slot and original function address. The OS enters the callback
with its own `r9`, so the native wrapper saves that register and derives the
FlowEVO data base from the active category 0 allocation descriptor at
`0x2009b21c`. In the tested guest state, that descriptor points eight bytes
before the allocation's data at `0x200f21f0`. The wrapper restores `r9` before
branching to the original callback. Normal Quit restores the slot before
releasing FlowEVO's OS-owned RAM.

The [recorded emulator result](../../demo/flowce/evidence/flowevo-on-irq.json)
has zero guest resets. The installed callback was the relocated native
function at `0x00f970c1`; one ON press changed the native count from 0 to 1.
An [instruction trace](../../demo/flowce/evidence/flowevo-on-native-trace.log)
entered the wrapper, loaded the allocated data base,
incremented the count, restored registers, and branched to the original
callback. After Quit and reopening normal SmartPad, the callback slot held
`0x0015f121`. The regular Quit validator also verified SmartPad and OS-handle
restoration.

The IRQ result above pressed ON at an idle prompt. A separate
[controlled cancellation run](../../demo/flowce/evidence/flowevo-on-cancel.json)
then entered `X^30−1` through the calculator keys and selected the original
F1 Algebra → Factor action. Without ON, the upstream console displayed the
complete factorization. With ON scheduled 300 ms after Enter, it displayed
**Interrupted**. Both paths began from the same saved guest state and Archive
snapshot. At the native ON counter write, a guest watchpoint found FlowCE in
evaluation phase 81 with Giac's `control_c_hook` set to the relocated
`focus_busy_tick()` function. The ON press and consumption counters both
reached one. The interrupted session then quit normally, restored usual
SmartPad and the original ON callback, and released the OS-owned allocation;
all stages had zero guest resets.

![FlowEVO displaying Interrupted after ON during Factor](evidence/flowevo-on-cancel.png)

This demonstrates Giac cancellation in the **emulator** for one timed
calculation. The earlier hardware `ON CANCEL` result came from the small
Phase 5 scaffold, not this full FlowEVO image. ON callback replacement and
Giac cancellation in the full image remain untested on physical hardware.

The [corrected-key 200 KB image](../../demo/flowce/evidence/flowevo-on-cancel-200k-keyfix.json)
was replayed separately. It entered lowercase `x^30−1`, completed the
uncancelled factorization, and displayed **Interrupted** for the timed ON
case. The native ON press and consumption counts were one; the watchpoint
again found Giac evaluation phase 81. Normal Quit restored the original ON
callback and released OS memory with zero guest resets. Its
[interrupted screen](evidence/flowevo-on-cancel-200k-keyfix.png) is an Evo
guest capture, not a physical result.

To reproduce the corrected-key result, build with the
[OS matrix trial flags](xip-native-os-matrix-trial.md#reproduce) and run:

```powershell
python demo/flowce/validate_xip_on_cancel.py .build/flowce/giac-guest-<run-id>
```

## Reproduce

From the repository root, build the historical owned XIP scanner image with
the ON trial:

```powershell
$env:EVO_MAIN_PIC_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_DATA_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_WORK_TRIAL='1'
$env:EVO_MAIN_XIP_RELOC_TRIAL='1'
$env:EVO_MAIN_XIP_SCAN_TRIAL='1'
$env:EVO_MAIN_RAM_FILE_TRIAL='1'
$env:EVO_MAIN_ARCHIVE_FILE_TRIAL='1'
$env:EVO_MAIN_ON_TRIAL='1'
python demo/flowce/probe_phase3_guest.py --main-direct
```

Use the `evidence_dir` printed by the build for validation:

```powershell
python demo/flowce/validate_xip_on_irq.py .build/flowce/giac-guest-<run-id>
python demo/flowce/validate_xip_on_cancel.py .build/flowce/giac-guest-<run-id>
```

The validator requires the installed callback to equal the relocated ELF
symbol, requires exactly one counted press and no guest reset, then runs the
existing owned-data and normal-Quit checks. It records `on-irq-verify.json`
and the supporting guest states and logs in the run directory.
The second validator stages the factorization, compares the control and
ON runs, stops at the ON counter write to check the live Giac hook and
evaluation phase, then verifies normal Quit. It records `cancel-verify.json`,
the control and interrupted screenshots, guest states, and the watchpoint log.

The historical image in that run was **2,025,228 bytes** and requested
**331,044 bytes** of OS-owned RAM. A later 431,044-byte bounded allocation
passed on the calculator, but it exercised only a short callback. The
corrected-key 200 KB image requests **431,576 bytes**; a
[matching bounded kit](hardware-owned-arena-431576-probe.md) passes only
in the emulator so far. Neither short physical probe establishes that the
full image or ON cancellation works on the calculator.
