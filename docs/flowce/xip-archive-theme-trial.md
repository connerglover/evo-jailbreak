---
title: FlowEVO Archive theme persistence trial
sidebar_position: 37
---

# FlowEVO Archive theme persistence trial

This emulator trial extends the [OS-owned Archive session image](xip-archive-session-trial.md)
so the original FlowCE `FocusUI` theme setting is stored in Archive too.
From the calculator's F5 More menu, the guest selects Themes, picks a
theme, and invokes the pinned FlowCE `focus_set_theme()` path. The native
file adapter writes a two-slot `FESETT0`/`FESETT1` record with a generation
and CRC. On a fresh guest boot, FlowCE reads the newest valid record before
drawing its UI. The session records (`FESESS0`/`FESESS1`) remain separate.

The image is **2,021,020 bytes**; the OS category 0 request is **330,924
bytes**. The guest-side installer remains **332 native bytes**. The image
was linked at `0x00ee2f60` and stored at `0x00e12930` in the recorded run.
These are emulator measurements, not fixed hardware addresses.

## Reproduce

Complete the common build prerequisites in the [scanner trial](xip-scanner-trial.md#reproduce-in-the-emulator).
From the repository root:

```powershell
$env:EVO_MAIN_PIC_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_DATA_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_WORK_TRIAL='1'
$env:EVO_MAIN_XIP_RELOC_TRIAL='1'
$env:EVO_MAIN_XIP_SCAN_TRIAL='1'
$env:EVO_MAIN_RAM_FILE_TRIAL='1'
$env:EVO_MAIN_ARCHIVE_FILE_TRIAL='1'
python demo/flowce/probe_phase3_guest.py --main-direct
$run='.build/flowce/giac-guest-<run-id>' # use the directory printed above
python demo/flowce/validate_pic_owned_data.py $run
python demo/flowce/validate_xip_archive_theme.py $run
python demo/flowce/validate_xip_archive_session.py $run
```

The theme validator uses the native guest keypad route to select themes 2
and 3, checks the resulting in-RAM indices and Archive record bytes, boots
fresh through `XIPSCAN.py`, and confirms theme 3 and the saved session
reload. It corrupts the newest theme record in a **copy** of emulator flash
and confirms fallback to theme 2. Finally it performs normal FlowCE Quit,
checks firmware RAM release, and reopens usual SmartPad. The session
validator then checks that the generic Archive adapter still restores
history and survives its own corrupt-record recovery case.

## Observed result

Both theme writes succeeded with zero native save failures. Fresh boot
loaded generation 2 and theme index 2; the damaged-copy boot loaded
generation 1 and theme index 1. Each boot also loaded the existing session
generation 3. The executable image stayed byte-for-byte unchanged after
the Archive writes. Normal Quit released the OS allocation and restored
usual SmartPad. The [native state record](../../demo/flowce/evidence/flowevo-xip-archive-theme.json)
contains the counters and slot generations. The image below is the guest
screen after selecting the third theme:

![FlowEVO theme selected through the original menu](evidence/flowevo-xip-archive-theme.png)

## Evidence boundary

The physical calculator has only run bounded memory probes, not this 2 MB
image or its direct Archive writes. The [330,888-byte probe](hardware-owned-arena-330k-probe.md)
matches the preceding session-only image; this theme-enabled image requests
**36 more bytes**. A loading-screen cold boot removed the older Phase 6
shell's in-RAM theme, but retained its Archive carriers. That physical
observation does not prove this new `FocusUI` record persists or reloads
there. Power loss during a write, Archive pressure, OS garbage collection,
and long-session stability remain untested. Other file types, platform
services, and FlowCE features still need porting before a 1:1 release.
