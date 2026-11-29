---
title: Callback battery service trial
sidebar_position: 61
---

# Callback battery service trial

FlowEVO's original status bar calls `evo_battery_level()` at startup and,
after a minute change, during idle refresh. Its icon takes levels 0–4. The
standard callback image still returns a fixed 4. This opt-in trial calls the
OS 7.1.0.4421 battery sampling routine instead.

## Firmware route

In the provisioned OS image, Thumb function `0x001051d0` is called by stock
firmware at `0x00104da2` and `0x00104e58`. It reads GPIO pin 11 after setting
threshold outputs on pins 5, 7, and 12, then returns a level in `r0`. The
routine also configures pins 8 and 9 and delays between samples, so it has
side effects and is not a public service contract. The trial calls its Thumb
pointer `0x001051d1` and clamps a raw 5 to FlowEVO's highest icon level 4.

The firmware bundle is a ZIP container. Addresses must be checked against
the **provisioned flash image**, not bytes at the same numeric offset in the
bundle file. A preliminary build using the latter calculation jumped into
invalid instructions and reset the emulator. The corrected address above is
checked by the [validator](../../demo/flowce/validate_callback_battery.py)
against the entry and both callers in provisioned flash.

## Reproduce in the emulator

From the repository root, with the supplied 7.1.0.4421 bundle, Arm GNU
Toolchain, Python, and sibling `ti84evo-emu` checkout:

```powershell
$env:EVO_MAIN_PIC_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_DATA_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_WORK_TRIAL='1'
$env:EVO_MAIN_XIP_RELOC_TRIAL='1'
$env:EVO_MAIN_XIP_SCAN_TRIAL='1'
$env:EVO_MAIN_HEAP_BYTES_TRIAL='200000'
$env:EVO_MAIN_RAM_FILE_TRIAL='1'
$env:EVO_MAIN_ARCHIVE_FILE_TRIAL='1'
$env:EVO_MAIN_BATTERY_TRIAL='1'
python demo/flowce/probe_phase3_guest.py --main-fiber
python demo/flowce/validate_callback_owned_fiber.py <evidence_dir>
python demo/flowce/validate_callback_battery.py <evidence_dir>
```

The probe transfers a roughly 2 MB native image through guest USB, installs
the guest scanner and opens SmartPad. The lifecycle validator replays keys,
calculation, session save, normal Quit, fresh boot, and usual SmartPad. The
battery validator checks the flashed firmware bytes, relocated native
counters, and lifecycle result.

## Measured result

The [checked record](../../demo/flowce/evidence/flowevo-callback-battery.json)
pins image SHA-256
`9c59a42a1d3ea859862271bcc25ee977e50225554b649653ef5614b480b52b0b`.
At the first key wait, the native call count was 1, the raw OS return was 5,
the icon level was 4, and the unresolved startup service count fell from 1
to 0. The callback lifecycle replay accepted `5` and `1`, calculated
`1+1 → 2`, saved and restored a session, normally quit, released the OS
allocation, and reopened usual SmartPad with zero guest resets.

The emulator drives the battery comparator pin high as a binary board input;
it does not model an analog threshold ladder or battery discharge. This
result proves the firmware routine executes and returns the emulator's full
reading through the guest callback path. Intermediate levels, minute rollover,
pin side effects over long sessions, and physical calculator behavior remain
unverified. Keep `EVO_MAIN_BATTERY_TRIAL` opt-in until those are checked.
