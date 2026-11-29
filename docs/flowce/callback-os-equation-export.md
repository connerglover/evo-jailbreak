---
title: Callback OS equation export
sidebar_position: 54
---

# FlowEVO callback to OS Y=

The [native OS equation writer](xip-os-equation-export-trial.md) was first
checked with the direct keypad image. This trial checks its Y1 path in the
full SmartPad callback image. It uses the pinned OS **7.1.0.4421** in the
emulator. The writer is an opt-in diagnostic bridge, not a stable firmware
API.

## Reproduce

Run from the repository root in PowerShell with the ARM toolchain, Python
dependencies, supplied OS bundle, and sibling `ti84evo-emu` build described
in the [owned callback trial](owned-callback-fiber-trial.md):

```powershell
$env:EVO_MAIN_PIC_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_DATA_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_WORK_TRIAL='1'
$env:EVO_MAIN_XIP_RELOC_TRIAL='1'
$env:EVO_MAIN_XIP_SCAN_TRIAL='1'
$env:EVO_MAIN_HEAP_BYTES_TRIAL='200000'
$env:EVO_MAIN_RAM_FILE_TRIAL='1'
$env:EVO_MAIN_ARCHIVE_FILE_TRIAL='1'
$env:EVO_MAIN_OS_EQUATION_TRIAL='1'
python demo/flowce/probe_phase3_guest.py --main-fiber
python demo/flowce/validate_callback_owned_fiber.py <evidence_dir>
python demo/flowce/validate_callback_os_equation_export.py <evidence_dir>
```

The builder prints `evidence_dir`. The lifecycle validator first checks
separate callback deliveries, native CAS, graph, File, saved session, Quit,
and SmartPad restoration with this exact image. The equation validator
copies its flash, confirms that OS USB initially returns `NF` for Y1,
delivers `5` and `1=>y1` through SmartPad key callbacks, reads native writer
counters, and presses Y= to quit. It then asks the guest OS USB endpoint for
Y1 and opens the OS Y= editor and Graph. Logs, states, memory dumps, and
screenshots remain in the printed `.build/flowce` directory.

## Observed emulator result

The [replay record](../../demo/flowce/evidence/flowevo-callback-os-equation-export.json)
reports one native writer hit, zero failures, and zero guest resets. Quit
restored the original SmartPad callback `0x00674390` and released the
category 0 allocation. Guest OS USB returned a type-7 Y1 resource with
flags `6` and tokens `02e4 0000` (Y1=`1`). The [native Y= editor](evidence/flowevo-callback-os-y1-editor.png)
showed `Y1=1`, and [OS Graph](evidence/flowevo-callback-os-y1-graph.png)
drew the expected horizontal line with 319 pixels in row 125. The same
OS writer also passed a wider token set in direct keypad mode; this
callback replay checks only `1=>y1`.

This does not establish a physical full-image launch. The owner observed
the earlier full image show its splash and then **RAM Cleared** on the first
key on real OS 7.1.0.4421 hardware. The owned callback image and OS Y=
writer have not been run on that hardware. The native Y1 object did not
survive a fresh emulator boot in the [persistence check](xip-os-equation-fresh-boot.md),
so this result covers a running session and normal Quit only.
