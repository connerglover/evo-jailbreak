---
title: Callback memory pressure recovery
sidebar_position: 65
---

# Callback memory pressure recovery

The guest-delivered **owned callback** image now has a checked memory-pressure
case. Both comparison images use a 150,000-byte Newlib heap, the supplied OS
7.1.0.4421, Archive XIP, and the SmartPad callback. Only the guarded image
enables the opt-in 60,000-byte early OOM threshold. This is a diagnostic
build, not the hardware release policy.

| Guest key path | Guarded image | Unguarded image |
| --- | --- | --- |
| Enter `x^99−1`, F1 Algebra → Factor, Enter | `factor(ans())` then `Out of memory`; no reset | RAM Cleared; one reset |
| Inspect native OOM counters | One early signal at 58,080 free bytes; one reserve release; no retry failure | No guard compiled in |
| Enter `1+1` after Factor | `2`; no reset | Previous session lost to reset |
| Repeat `factor(x^99−1)` in the same session | Second `Out of memory`; pressure and reserve-release counters both reach two | Not reached |
| Normal Quit and reopen SmartPad | History saved, category 0 allocation released, original SmartPad callback restored | Not reached |
| Separate `factor(x^30−1)` control | Complete factorization; zero pressure triggers | Not needed for the failure comparison |

The unguarded trace also stopped at the supplied firmware's secure-fault
handler, `0x100bcde0`, before the reset. The [machine-readable result](../../demo/flowce/evidence/flowevo-callback-oom-150k.json)
contains both image hashes, counters, console rows, and screenshot hashes.
The [fault stop](../../demo/flowce/evidence/flowevo-callback-oom-fault.log)
and [reset report](../../demo/flowce/evidence/flowevo-callback-oom-reset.log)
are separate artifacts from the same repeatable key sequence.

![Guarded Factor result](evidence/flowevo-callback-oom-message.png)

![Arithmetic after OOM](evidence/flowevo-callback-oom-recovered.png)

![Unguarded RAM Cleared result](evidence/flowevo-callback-oom-baseline-reset.png)

## Build and replay

From the repository root in PowerShell, build the guarded image:

```powershell
$env:EVO_MAIN_PIC_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_DATA_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_WORK_TRIAL='1'
$env:EVO_MAIN_XIP_RELOC_TRIAL='1'
$env:EVO_MAIN_XIP_SCAN_TRIAL='1'
$env:EVO_MAIN_HEAP_BYTES_TRIAL='150000'
$env:EVO_MAIN_RAM_FILE_TRIAL='1'
$env:EVO_MAIN_ARCHIVE_FILE_TRIAL='1'
$env:EVO_MAIN_OOM_TRIAL='1'
$env:EVO_MAIN_OOM_HEADROOM_TRIAL='60000'
python demo/flowce/probe_phase3_guest.py --main-fiber
python demo/flowce/validate_callback_owned_fiber.py .build/flowce/giac-guest-<guarded-run>
```

Keep those options and build the matching unguarded image:

```powershell
$env:EVO_MAIN_OOM_TRIAL='0'
python demo/flowce/probe_phase3_guest.py --main-fiber
python demo/flowce/validate_callback_oom_recovery.py `
  .build/flowce/giac-guest-<guarded-run> `
  .build/flowce/giac-guest-<unguarded-run>
```

The builder prints each run directory. The validator requires a complete
callback lifecycle for the guarded hash; checks each input, result, counter,
save, and cleanup state in guest RAM, including a second OOM in one session;
then reproduces the unguarded reset and
breakpoint. Its work directory under `.build/flowce` retains screenshots,
states, and emulator logs. The recorded guarded image hash is
`9bc8262511c0fe7daf04cfff983be060f283b36b1c4b9905989acf584cd37626`;
the unguarded hash is
`c173451926cc0bb1b17ed3ceffc476dc1d0978689605f8401164801a9153c961`.

## What remains open

The early signal makes **this one** 150 KB factorization recover. It does not
fix every allocation failure: uSTL's `USTL_THROW` is empty in this ARM build,
so an allocation that exhausts the remaining headroom can still reach the
null-copy fault described in the [memory pressure investigation](xip-memory-pressure-trial.md).
The threshold can also interrupt work that a larger unguarded heap completes.
The current comparison has no physical full-image test, no CE side-by-side
OOM reference, and no broad stress coverage for CAS, graphing, files, or long
sessions. Hardware first-key behavior already differs from the emulator, so
these results do not authorize transfer of the full diagnostic image.
