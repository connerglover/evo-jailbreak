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

The emulator normally drives the battery comparator pin high. This result
proves the firmware routine executes and returns that full reading through
the guest callback path. It does not prove that the routine is safe as an
application battery service at other levels.

## Comparator and OS threshold race

The sibling emulator now has an optional synthetic comparator setting. With
the same pinned image and saved Home state, reproduce the partial-level
check after building its current CLI:

```powershell
cargo build --release -p evo-cli --manifest-path ../ti84evo-emu/Cargo.toml
python demo/flowce/validate_callback_battery_race.py <evidence_dir>
```

The [race record](../../demo/flowce/evidence/flowevo-callback-battery-race.json)
shows one native battery read at each synthetic rank. Rank 8 returned raw 5;
rank 7 returned raw 0. [Before the second comparator delay](../../demo/flowce/evidence/flowevo-battery-code4.log)
at rank 7, FlowEVO's firmware call had selected GPIO output `0x26`
(threshold code 4).
During that delay, a [watchpoint](../../demo/flowce/evidence/flowevo-battery-overwrite.log)
stopped at the BSP GPIO write `0x0015cc74` with output `0x06`.
The [GDB register capture](../../demo/flowce/evidence/flowevo-battery-writer-gdb.log)
shows LR `0x00105453`, returning to the stock threshold helper at
`0x00105444`. This is evidence that an OS path can change the threshold pins
while the application is sampling them in this emulator replay. The synthetic
rank is not a calibrated voltage or charge percentage.

The direct firmware call therefore cannot be treated as a reliable
intermediate-level adapter. A future implementation needs an OS-owned cached
level or a synchronized sampling contract, plus checks for minute rollover,
long sessions, and physical calculator behavior. Keep
`EVO_MAIN_BATTERY_TRIAL` opt-in.

The [read-only OS cache trial](callback-battery-cache.md) avoids these GPIO
writes and has a separate emulator validation path.
