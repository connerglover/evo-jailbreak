---
title: Matrix IRQ isolation trial
sidebar_position: 59
---

# Matrix IRQ isolation trial

The full FlowEVO image shows its splash on Conner's OS 7.1.0.4421 Evo, but
the first physical key has repeatedly led to **RAM Cleared**. In the
emulator, the same key works while the firmware's matrix IRQ 13 handler runs.
The current FlowEVO input adapter also reads the keypad row registers
directly while it stays inside a SmartPad callback. This opt-in experiment
asks whether the firmware's IRQ 13 work conflicts with that direct reader on
the physical calculator. It does not assume that conflict is the cause.

The native runtime reads `NVIC_ISER0` at `0xE000E100`, writes bit 13 to
`NVIC_ICER0` at `0xE000E180` immediately before upstream `main1()`, and
restores bit 13 on a normal return. It preserves every other NVIC enable
bit and keeps the separate ON-key IRQ 0 enabled. The original `EVO_MAIN_ON_TRIAL`
callback remains installed, so ON cancellation can still run. This is an
OS-specific diagnostic, **not a hardware-verified release**; an abnormal
exit may bypass the restore.

## Emulator evidence

Two images were built from the same source and 200 KB Newlib-heap settings,
with only `EVO_MAIN_IRQ13_MASK_TRIAL` differing. The
[comparison](../../demo/flowce/evidence/flowevo-irq13-mask.json) observed:

| State | Unmasked control `NVIC_ISER0` | Masked image `NVIC_ISER0` |
| --- | ---: | ---: |
| Home before launch | `0x11006001` | `0x11006001` |
| FlowEVO splash | `0x11006001` | `0x11004001` |
| After key 5 | IRQ 13 enabled | IRQ 13 disabled |
| After normal Quit | — | `0x11006001` |

Both images showed identical reviewed editor pixels after key **5**. The
masked image counted one mask and one restore, passed the 15-stage native
math/menu/graph and OS-owned-memory checks, saved and reopened named files
across fresh guest boots, and recovered from a corrupt latest Archive slot.
Its ON interrupt still entered native code; during `factor(X^30−1)`, ON
produced **Interrupted** and normal Quit restored the original callback.
The [reviewed editor](evidence/flowevo-irq13-mask-first5.png) is from the
packaged trial. These are emulator results only.

The exact [package](../../deliver/FLOWIRQ/manifest.json) contains the
2,025,836-byte image in [`GIACTXT.8mp2`](../../deliver/FLOWIRQ/GIACTXT.8mp2)
and the 332-byte-scanner [`FLOWIRQ.py`](../../deliver/FLOWIRQ/FLOWIRQ.py).
The [fresh guest USB replay](../../deliver/FLOWIRQ/validate.json) installed
those files, traced native `main1()`, showed the splash, accepted **5**,
returned through normal Quit, released its OS allocation, restored IRQ 13,
and reopened usual SmartPad with zero guest resets. The OS changed another
interrupt enable bit after the key in this replay, so the validator checks
the IRQ 13 bit at that point rather than demanding an identical whole word.

## Reproduce

Use the Phase 3 ARM/PIC/Newlib setup in the
[XIP scanner trial](xip-scanner-trial.md). Run the following once without
the IRQ mask flag to obtain `$control`, then set the flag and run it again
to obtain `$masked`. Set `$control` and `$masked` to the two printed run
directories.

```powershell
$env:EVO_MAIN_PIC_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_DATA_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_WORK_TRIAL='1'
$env:EVO_MAIN_XIP_RELOC_TRIAL='1'
$env:EVO_MAIN_XIP_SCAN_TRIAL='1'
$env:EVO_MAIN_ON_TRIAL='1'
$env:EVO_MAIN_HEAP_BYTES_TRIAL='200000'
$env:EVO_MAIN_RAM_FILE_TRIAL='1'
$env:EVO_MAIN_ARCHIVE_FILE_TRIAL='1'
Remove-Item Env:EVO_MAIN_IRQ13_MASK_TRIAL -ErrorAction SilentlyContinue
python demo/flowce/probe_phase3_guest.py --main-direct
$control = '.build/flowce/giac-guest-<first-run-id>'
$env:EVO_MAIN_IRQ13_MASK_TRIAL='1'
python demo/flowce/probe_phase3_guest.py --main-direct
$masked = '.build/flowce/giac-guest-<second-run-id>'
python demo/flowce/validate_pic_owned_data.py $masked
python demo/flowce/validate_xip_archive_named.py $masked
python demo/flowce/validate_xip_on_irq.py $masked
python demo/flowce/validate_xip_on_cancel.py $masked
python demo/flowce/validate_xip_irq13_mask.py $masked $control
python demo/flowce/build_irq13_mask_launcher.py $masked
python demo/flowce/validate_flowevo_hardware_launcher.py $masked `
  --kit deliver/FLOWIRQ --first-key 5 `
  --output .build/flowce/flowirq-validation
```

The build and validator scripts check image and package hashes, the exact
NVIC bit transition, native counters, first-key screen, ON cancellation,
Archive recovery, normal Quit, and original SmartPad restoration. The
disposable flash, states and traces are under the two run directories and
`.build/flowce/flowirq-validation/`.

## Optional later calculator check

This package has **not** run on physical hardware. A RAM clear remains
possible. Save calculator data you need before attempting the test.

1. Confirm usual SmartPad opens. Remove the old `GIACTXT MPY` from
   **Mem Management/Delete → Python Programs** if it remains; leave
   unrelated files alone.
2. Send `deliver/FLOWIRQ/GIACTXT.8mp2` with WebTILP and `FLOWIRQ.py` as a
   Python program. Run **FLOWIRQ** once. Expect `NATIVE 42`; if it differs,
   stop before opening SmartPad.
3. Quit Python and open SmartPad. If the FlowEVO splash appears, press **5**
   once. Record whether the editor appears or the calculator shows
   **RAM Cleared**. Stop after a reset.
4. If the editor appears, press **2nd+Y=** to quit and reopen SmartPad once.
   Record whether its usual screen returns. Leave calculations and ON
   cancellation for a later test.

A successful first key would make IRQ 13 interaction a strong candidate for
the earlier failure, but would not by itself prove the root cause or full
application safety. A reset would show that masking IRQ 13 was insufficient;
the direct reader, ON hook, callback lifetime, memory movement, and other
hardware differences would remain open. The full 1:1 port is still pending.
