---
title: Catalog search trial
sidebar_position: 58
---

# Catalog search trial

The pinned FlowCE v2.4 build contains its own command Catalog. This trial
replays the original Catalog through the OS-owned XIP FlowEVO image on the
OS 7.1.0.4421 guest. It tests one search, template insertion and native
calculation; it does not establish all Catalog entries or CE visual parity.

## Guest result

From the original console, **2nd, 0** opened [Commands](../../demo/flowce/evidence/flowevo-catalog-search-sin.png).
The Evo alpha keys entered `sin`; the screen showed **19 matches** with
`sin` selected. **Enter** inserted the upstream
[`sin( )` math template](../../demo/flowce/evidence/flowevo-catalog-insert-sin.png).
Entering `0` and pressing **Enter** reached the
[answer screen](../../demo/flowce/evidence/flowevo-catalog-evaluate-sin.png).
The native console history contained `sin(0)` followed by `0`, and the
native input adapter's return counter reached 28. No guest reset occurred.
The [machine-readable record](../../demo/flowce/evidence/flowevo-catalog-search.json)
pins the image and the four reviewed screen states.

The validator masks only the upper-right OS status icon (`x=270..319`,
`y=0..17`) when comparing pixels, because that icon changed between clean
guest boots. The search rows, template and answer pixels remain compared.

## Reproduce

Use the Phase 3 ARM/PIC/Newlib setup in the
[XIP scanner trial](xip-scanner-trial.md). From the repository root:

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
python demo/flowce/probe_phase3_guest.py --main-direct
python demo/flowce/validate_xip_catalog_search.py `
  .build/flowce/giac-guest-<printed-run-id>
```

The validator copies the guest's `main-direct-third.flash` before replay,
so the baseline state and flash remain paired. It drives the physical-key
positions for 2nd, 0, alpha S, I and N, Enter, then 0 and Enter. It checks
all four screens, zero resets and the actual native console history.
Artifacts remain under the run's `catalog-search-validation/` directory.

This is emulator evidence. The Catalog path, keypad mapping and native
evaluation have not been tested on the physical Evo. Search editing,
category filters, every command, localization and CE screen comparison are
still open.
