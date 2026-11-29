---
title: Read-only OS battery cache trial
sidebar_position: 62
---

# Read-only OS battery cache trial

The [direct sampler trial](callback-battery-trial.md) found that the OS can
rewrite the battery comparator threshold while FlowEVO is sampling it. This
opt-in callback build instead reads the OS power check's one-byte class at
`0x20013600`. It never writes the GPIO threshold pins.

## Firmware evidence

In the provisioned OS 7.1.0.4421 image, the power check starting at
`0x00152eb4` tests GPIO pin 11 at threshold codes 7 through 0. It clamps
the resulting class to 0–7 and stores it with `strb r0, [r6]` at
`0x00153058`, where `r6` is `0x20013600`. The
[guest instruction trace](../../demo/flowce/evidence/flowevo-battery-cache-store.log)
records that store during a fresh synthetic rank-4 boot. A separate OS
handler at `0x00163ce6` loads the byte and calls the threshold setter at
`0x00105444`; that handler was identified by the
[direct-sampler race](callback-battery-trial.md#comparator-and-os-threshold-race).

The [nine-boot check](../../demo/flowce/evidence/flowevo-callback-battery-cache.json)
used the emulator's synthetic comparator ranks 0–8. The OS stored classes
`7, 7, 6, 5, 4, 3, 2, 1, 0` respectively. Class 0 is the fullest reading;
class 7 is the lowest. These are **firmware classes**, not measured voltages
or percentages.

FlowCE's icon takes 0–4 in the opposite direction. The adapter uses
`((7 - class) * 4 + 3) / 7`, yielding icon levels
`4, 3, 3, 2, 2, 1, 1, 0` for classes 0–7. This is an explicit quantization
choice, not a claim that CE and Evo battery thresholds match. An out-of-range
byte falls back to icon level 4 and increments a diagnostic counter.

## Reproduce

Build the callback image from the repository root with the supplied firmware,
Arm GNU Toolchain, Python, and sibling `ti84evo-emu` checkout:

```powershell
$env:EVO_MAIN_PIC_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_DATA_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_WORK_TRIAL='1'
$env:EVO_MAIN_XIP_RELOC_TRIAL='1'
$env:EVO_MAIN_XIP_SCAN_TRIAL='1'
$env:EVO_MAIN_HEAP_BYTES_TRIAL='200000'
$env:EVO_MAIN_RAM_FILE_TRIAL='1'
$env:EVO_MAIN_ARCHIVE_FILE_TRIAL='1'
$env:EVO_MAIN_BATTERY_CACHE_TRIAL='1'
python demo/flowce/probe_phase3_guest.py --main-fiber
python demo/flowce/validate_callback_owned_fiber.py <evidence_dir>
python demo/flowce/validate_callback_battery_cache.py <evidence_dir>
```

The last validator requires the emulator CLI's `--battery-cutoff` option,
runs nine fresh OS boots, reads the OS cache in each saved guest state, then
changes the comparator from rank 8 to rank 4 in a restored running session.
It presses `5`, traces the firmware matrix interrupt, and watches for cache
writes during another 2.2 billion guest cycles. It then checks the native
FlowEVO counter and value at startup. The lifecycle replay
checks guest USB delivery, keys, calculation, session save and fresh-boot
restore, normal Quit, allocation release, and usual SmartPad.

The checked callback image SHA-256 is
`ab00cf4092a9ac14abeb0c2aa6022042f3fc6a1cebc138fb6dcf90d1a07ca229`.
At its first key wait, the OS cache and FlowEVO's read value were both 0,
the native cache-read counter was 1, the invalid-value counter was 0,
and the unresolved startup-service count was 0. The lifecycle replay
reported zero guest resets.

The [running-session rank-change log](../../demo/flowce/evidence/flowevo-battery-cache-rank-change.log)
records 13 firmware matrix-interrupt entries during the synthetic `5` replay,
no write to the cache, and zero guest resets. The cache remained class 0
although a fresh boot at rank 4 stored class 4. Thus this byte is not a
verified live battery meter in the tested 2.2-billion-cycle interval. It may
be refreshed by a later or different OS action; that has not been measured.

## Limits

The byte address and firmware instructions are specific to the supplied OS
7.1.0.4421. The physical calculator has not run this full callback build or
confirmed the cache address. The emulator's comparator ranks are synthetic,
and the icon mapping is approximate. The one running-session rank change did
not refresh the class, so battery-change behavior, sleep and wake, longer
sessions, and actual voltage thresholds remain unresolved. Keep
`EVO_MAIN_BATTERY_CACHE_TRIAL` opt-in until those are checked.
