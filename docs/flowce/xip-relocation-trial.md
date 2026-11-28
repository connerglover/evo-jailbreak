---
title: FlowEVO relocated Archive execution trial
sidebar_position: 34
---

# FlowEVO relocated Archive execution trial

This **emulator diagnostic** executes the same upstream FlowCE 2.4 `main1()`
path with a different link and Archive address. It extends the
[OS allocated work memory trial](pic-owned-work-trial.md). The guest still
receives the native image through an Archive module, Python installer, and
SmartPad callback.

| Address | Value |
| --- | --- |
| Linked XIP base | `0x00ee2f60` |
| Actual Archive XIP base | `0x00e13210` |
| Runtime delta | `-851,280` bytes |
| OS allocated data base | `0x200f21f0`, linked at `0x20100000` |

The entry reads its actual Thumb address, clears the Thumb low bit, and
passes it to the bootstrap. The bootstrap copies initialized data from the
actual Archive location and adjusts all RAM-resident pointers that target
either the moved data block or the actual XIP location. It also reads its
relocation table at the actual XIP location. The constructor table remains
read-only in Archive, so the startup loop adds the XIP delta when calling
each constructor. These are targeted changes to the diagnostic loader; the
large image remains a firmware-specific experiment.

## Reproduce

Use the same pinned OS 7.1.0.4421 bundle, Arm GNU Toolchain 14.2.1, Python,
WSL, and sibling `ti84evo-emu` checkout as the work memory trial. From the
repository root:

```powershell
python demo/flowce/probe_phase3.py --scope all --jobs 4
python demo/flowce/probe_upstream_ui.py --all
python demo/flowce/probe_pic_compile.py --scope all --jobs 4 --nontext-data
python demo/flowce/probe_pic_support.py --nontext-data
wsl --exec bash demo/flowce/build_pic_newlib_wsl.sh --nontext-data
$env:EVO_MAIN_PIC_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_DATA_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_WORK_TRIAL='1'
$env:EVO_MAIN_XIP_RELOC_TRIAL='1'
python demo/flowce/probe_phase3_guest.py --main-direct
$run='.build/flowce/giac-guest-<run-id>'
python demo/flowce/audit_xip_relocation.py "$run/attempt-0.elf"
python demo/flowce/validate_pic_owned_data.py $run
python demo/flowce/probe_main_quit.py $run `
  --start-flash "$run/before-smartpad.flash" `
  --start-state "$run/main-direct-third.state"
python demo/flowce/probe_main_graph_quit.py $run
Remove-Item Env:EVO_MAIN_XIP_RELOC_TRIAL
Remove-Item Env:EVO_MAIN_PIC_OWNED_WORK_TRIAL
Remove-Item Env:EVO_MAIN_PIC_OWNED_DATA_TRIAL
Remove-Item Env:EVO_MAIN_PIC_TRIAL
```

The guest command selects the first measured Archive placement without
relinking. The audit lists every flash-site relocation. The independent RAM
validator replays from saved Home state, breaks at the **actual** app entry,
and compares all 77,016 initialized bytes after applying the ELF relocations
to both RAM and flash pointers. The [memory record](../../demo/flowce/evidence/flowevo-xip-relocation.json),
[flash-site inventory](../../demo/flowce/evidence/flowevo-xip-relocation-audit.json),
[console Quit record](../../demo/flowce/evidence/flowevo-xip-relocation-quit.json),
and [graph Quit record](../../demo/flowce/evidence/flowevo-xip-relocation-graph-quit.json)
are committed.

## Observed result

The 2,018,748-byte image reached `main1()` through SmartPad at the shifted
Archive address. All 12,087 `R_ARM_RELATIVE` records were inspected: 7,804
RAM-to-flash and 4,246 RAM-to-RAM pointers were applied and byte-compared.
The 32 flash-to-flash records were one linked-base literal in entry, four
loader literals, and 27 constructor pointers; these are interpreted with
the runtime delta rather than patched in flash. The five flash-to-RAM words
are linked RAM bounds used by entry and bootstrap to compute offsets.

The visible sequence again produced `2`, `5`, and `10`; the factor menu,
symbolic input, and graph pan, zoom, trace, and table passed. Fifteen guest
stages reported zero resets. Console Quit and graph Quit released the OS
allocation, restored the callback slot, and reopened usual SmartPad. The
graph path used 67,732 bytes of the OS-backed heap.

![FlowEVO arithmetic at relocated Archive address](evidence/flowevo-xip-relocated-arithmetic.png)

![FlowEVO graph at relocated Archive address](evidence/flowevo-xip-relocated-graph.png)

## Evidence boundary and remaining work

This trial's installer knows the measured Archive address in advance: the
host-side probe reads the flash image and generates a Python hook for that
address. The later [guest-side scanner trial](xip-scanner-trial.md) removed
that dependency **in the emulator**. The image still needs a proven
306,204-byte memory request
on physical hardware, stable OS handles, completed platform services, and
full FlowCE parity. The owner's previous 96,624-byte test does not cover
those conditions. Do not transfer this diagnostic image as a release.
