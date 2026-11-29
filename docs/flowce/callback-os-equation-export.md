---
title: Callback OS equation export
sidebar_position: 54
---

# FlowEVO callback to OS Y=

The [native OS equation writer](xip-os-equation-export-trial.md) was first
checked with the direct keypad image. This trial checks Y1 through Y9 in the
full SmartPad callback image. It uses the pinned OS **7.1.0.4421** in the
emulator. The writer is an opt-in diagnostic bridge, not a stable firmware
API or part of the standard hardware kit.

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
foreach ($slot in 1..9) {
  python demo/flowce/validate_callback_os_equation_export.py <evidence_dir> --slot $slot
}
```

The builder prints `evidence_dir`. The lifecycle validator first checks
separate callback deliveries, native CAS, graph, File, saved session, Quit,
and SmartPad restoration with this exact image. For each slot, the equation
validator copies its flash, confirms that OS USB initially returns `NF`,
delivers the slot number and `N=>yN` through SmartPad key callbacks, reads
native writer counters, and presses Y= to quit. It then asks the guest OS
USB endpoint for that slot and opens the OS Y= editor and Graph. Logs,
states, memory dumps, and screenshots remain in the printed `.build/flowce`
directory.

## Observed emulator result

All nine [replay records](../../demo/flowce/evidence/flowevo-callback-os-equation-export.json)
were made with native image SHA-256
`7f33e3dadfc47c8af840b1d3bbff8965b50e54fbac1a43b93feb4aff4c6b1744`.
Each reports one native writer hit, zero failures, zero guest resets, the
original SmartPad callback `0x00674390` after Quit, OS USB type-7 flags `6`,
and 319 pixels in the expected Graph row. The separate records for
[Y2](../../demo/flowce/evidence/flowevo-callback-os-equation-export-y2.json),
[Y3](../../demo/flowce/evidence/flowevo-callback-os-equation-export-y3.json),
[Y4](../../demo/flowce/evidence/flowevo-callback-os-equation-export-y4.json),
[Y5](../../demo/flowce/evidence/flowevo-callback-os-equation-export-y5.json),
[Y6](../../demo/flowce/evidence/flowevo-callback-os-equation-export-y6.json),
[Y7](../../demo/flowce/evidence/flowevo-callback-os-equation-export-y7.json),
[Y8](../../demo/flowce/evidence/flowevo-callback-os-equation-export-y8.json),
and [Y9](../../demo/flowce/evidence/flowevo-callback-os-equation-export-y9.json)
record the respective USB tokens `03e4` through `0ae4`. The [Y1 editor](evidence/flowevo-callback-os-y1-editor.png)
and [graph](evidence/flowevo-callback-os-y1-graph.png),
[Y3 editor](evidence/flowevo-callback-os-y3-editor.png)
and [graph](evidence/flowevo-callback-os-y3-graph.png), and
[Y9 editor](evidence/flowevo-callback-os-y9-editor.png)
and [graph](evidence/flowevo-callback-os-y9-graph.png) are saved as visual
samples. The direct keypad mode separately covers a wider token set;
this callback replay covers one constant expression per slot.

The pinned FlowCE main loop also saves an ordinary calculation result to
its default `Y2` slot. In the opt-in image, the lifecycle replay of `1+1`
registered one native OS writer hit, and a guest OS USB read after Quit
returned Y2 tokens `03e4 0000` (`2`). This existing FlowCE behavior would
modify an OS equation without an explicit `=>y2` input. We have kept the
bridge out of the standard FlowEVO hardware kit pending a user-facing
decision on that behavior and physical testing.

This does not establish a physical full-image launch. The owner observed
the earlier full image show its splash and then **RAM Cleared** on the first
key on real OS 7.1.0.4421 hardware. The owned callback image and OS Y=
writer have not been run on that hardware. The native Y1 object did not
survive a fresh emulator boot in the [persistence check](xip-os-equation-fresh-boot.md),
so this result covers a running session and normal Quit only.
