---
title: FlowCE equation Archive trial
sidebar_position: 47
---

# FlowCE equation Archive trial

The pinned standard FlowCE v2.4 console can export a result to `Y0`–`Y9`
and import it through File → Expression Y0–Y9. The Evo diagnostic now connects
those **original UI actions** to CRC checked, two generation FlowEVO Archive
records. This is app owned equation storage. It does not create an Evo OS
equation variable visible to the OS graph editor or TI Connect Evo.

## Reproduce

Set the seven main trial switches, then build and validate from the repository
root with OS bundle 7.1.0.4421, Arm GNU Toolchain, Python, and the sibling
emulator checkout:

```powershell
$env:EVO_MAIN_PIC_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_DATA_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_WORK_TRIAL='1'
$env:EVO_MAIN_XIP_RELOC_TRIAL='1'
$env:EVO_MAIN_XIP_SCAN_TRIAL='1'
$env:EVO_MAIN_RAM_FILE_TRIAL='1'
$env:EVO_MAIN_ARCHIVE_FILE_TRIAL='1'
python demo/flowce/probe_phase3_guest.py --main-direct
python demo/flowce/validate_xip_equations.py .build/flowce/giac-guest-<run-id>
python demo/flowce/validate_pic_owned_data.py .build/flowce/giac-guest-<run-id>
python demo/flowce/validate_xip_archive_named.py .build/flowce/giac-guest-<run-id>
```

Replace `<run-id>` with the directory printed by the first command. The
validation sends the large carrier through guest USB, uses physical keypad
positions to type `1=>y1` in upstream FlowCE, selects the upstream import
action, and inspects the resulting edit line and native counters. It then
boots a new guest from the saved Archive flash, reinstalls through the guest
scanner, and imports Y1 again.

The [checked result](../../demo/flowce/evidence/flowevo-xip-equations.json)
records a 2,024,944 byte image, a three byte `EQY1` record, one native
Archive save, one read in the first boot, and one read after fresh boot with
no fresh save. Both imports produced `1=>y1` in FlowCE's edit line. The
independent Archive parser checks the record's ID, generation and CRC.
The [named-session regression](../../demo/flowce/evidence/flowevo-equation-named-regression.json)
checks Save As, a second generation, a second filename, fresh boot reload,
corrupt latest fallback, and Quit after FlowCE has created equation records.
The [owned RAM result](../../demo/flowce/evidence/flowevo-equation-owned-data.json)
uses a 331,012 byte OS allocation in the emulator; the equation test itself
does not establish that allocation on hardware.

![FlowCE exports Y1 in the emulator](evidence/flowevo-equation-export.png)

![FlowCE imports Y1 after fresh emulator boot](evidence/flowevo-equation-fresh-import.png)

## Format boundary

FlowCE's `tokenize()` supplies a two byte little endian token length followed
by token bytes to the CE equation creation API. The Evo adapter verifies that
length before saving it to `EQY0`–`EQY9`. On read, it verifies the header
again and passes only the token bytes and token length to FlowCE's unchanged
`detokenize()`. The `Y0` token number is `0x19`; `Y1` through `Y9` are
`0x10` through `0x18`. The adapter maps that nonsequential numbering to the
expected record name. The stored binary record can contain zero bytes.

This trial uses the app's Archive module service and private OS 7.1 addresses
observed in the emulator. The physical calculator has run smaller native
callbacks and allocator probes, but has **not** installed this 2 MB image or
tested equation storage. The Evo OS equation format, cross app variable
interoperability, Archive pressure, interrupted writes, and physical power
cycle behavior remain unproven. Matrix import is still a placeholder.
