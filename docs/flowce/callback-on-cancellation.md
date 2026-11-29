---
title: Callback ON cancellation trial
sidebar_position: 63
---

# Callback ON cancellation trial

This opt-in FlowEVO build checks whether the full SmartPad callback image can
interrupt native Giac work with the Evo's ON key. It uses the same OS
7.1.0.4421 firmware callback at `0x200102b4` as the earlier
[direct-input trial](xip-on-interrupt-trial.md), but feeds the main UI through
SmartPad key events and an owned fiber.

## Reproduce

From the repository root, with the supplied firmware, Arm GNU Toolchain,
Python, and sibling `ti84evo-emu` checkout:

```powershell
$env:EVO_MAIN_PIC_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_DATA_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_WORK_TRIAL='1'
$env:EVO_MAIN_XIP_RELOC_TRIAL='1'
$env:EVO_MAIN_XIP_SCAN_TRIAL='1'
$env:EVO_MAIN_HEAP_BYTES_TRIAL='200000'
$env:EVO_MAIN_RAM_FILE_TRIAL='1'
$env:EVO_MAIN_ARCHIVE_FILE_TRIAL='1'
$env:EVO_MAIN_ON_TRIAL='1'
python demo/flowce/probe_phase3_guest.py --main-fiber
python demo/flowce/validate_callback_owned_fiber.py <evidence_dir>
python demo/flowce/validate_callback_on_cancel.py <evidence_dir>
```

The validator starts from the guest USB-installed image at its first splash
key wait. It enters `x^99-1` through guest keys, chooses F1 Algebra → Factor,
and runs an uncancelled control. In the timed run, it presses ON while the
native Giac cancellation hook is installed. A watchpoint stops at the native
ON counter write and checks FlowCE phase 81 and the relocated
`focus_busy_tick` pointer. It then checks the result, saved session, normal
Quit, released OS allocation, original ON callback, and usual SmartPad.

The checked image SHA-256 is
`d22cddcb3eeef5859664d6e7e2cab454ee591ff78c1be303e2bd97dbd97b7722`.
The [summary](../../demo/flowce/evidence/flowevo-callback-on-cancel.json)
records the full control factorization and **Interrupted** on the timed run.
The [watchpoint log](../../demo/flowce/evidence/flowevo-callback-on-write.log)
stopped at guest cycle 4,181,100,069 with one ON event. Native counters
ended at one press and one consumed event. The original firmware callback
pointer `0x0015f121` was restored before the image allocation was released;
SmartPad reopened with zero guest resets. The Interrupted screenshot SHA-256
is `65922374b19b31d8af11885ee355b0bf40524de9920c9d066653c3f6d116ec0f`.

![FlowEVO displaying Interrupted after ON during native Factor](evidence/flowevo-callback-on-cancel.png)

## Cleanup bug found in the callback trial

The first ON-enabled callback image displayed **Interrupted**, but its normal
Quit path left the ON slot pointing at relocated code in the released native
allocation. The callback's early Quit branch now restores the original ON
pointer before restoring SmartPad and returning. The validator checks this
pointer after Quit and after reopening SmartPad. The separate fiber-completion
branch already restored it.

## Evidence boundary

This is one factorization and one timed ON press in the emulator. The timing
uses the guest callback delivery path and does not establish physical keypad
latency, IRQ safety, or behavior under other long calculations. The earlier
full-image direct-input trials cleared RAM on the owner's calculator after
their first splash key. This callback image has **not** run on physical
hardware. The existing `deliver/FLOWCB` package is a different image and
does not include this opt-in ON hook.

A subsequent rebuilt ON image passed the [full callback package and step/form
integration replay](callback-on-integration.md). The image documented above
predated the probability Tests-card repair and is not that package. Physical
execution remains open.
