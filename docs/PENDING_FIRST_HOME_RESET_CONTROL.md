# Pending first-Home Reset RAM control

`tools/validate_first_home_pending_reset_same_flash.py` checks an unfinished
three-stage Archive install through the calculator OS's Reset RAM menu in the
headless TI-84 Evo emulator. It uses OS 7.1.0.4421 and a host-seeded, pre-GC
fixture. It is an emulator control, not a calculator installer.

First run `python tools/validate_first_home_raw_three_guest.py` and retain its
complete `.build/first-home-raw-three-*` output directory. Then run:

```powershell
python tools/validate_first_home_pending_reset_same_flash.py --fixture .build/first-home-raw-three-<id> --case progress1
python tools/validate_first_home_pending_reset_same_flash.py --fixture .build/first-home-raw-three-<id> --case torn1
```

The validator builds a fresh pending flash copy from the fixture's preboot
image. It cold boots to the first-tile RAM wrapper at `0x20171200` and checks
the stopped PC, wrapper bytes, marker, two callback pointers, Home counts,
zero guest resets, and unchanged persistent Archive. Only after those checks,
GDB changes guest RAM: it sets the first-tile marker, restores both pointers
to the stock callback, and moves PC to that callback. It saves and resumes a
Home state against the **same flash file**, then verifies that the journal is
still pending and that the Archive has not changed.

The OS Reset RAM menu is then driven from that paired Home state. The menu
steps before reset retain the pending Archive. The reset request reports one
guest reset; the following Home step completes raw stages 1 and 2. The
validator checks exact stage and journal-slot bytes, unchanged signed-image
bytes, journal progress 3, callback marker 85, and the pinned Home screenshot.

In the checked emulator run, both `progress1` and `torn1` passed. The evidence
directories were `.build/pending-reset-same-flash-bugrjxlp` and
`.build/pending-reset-same-flash-9nov17w4`. Each contains per-step reports,
saved states, screenshots, flash, and `summary.json`. These are disposable
local artifacts. No physical calculator was exercised.

This does not close the installer trust or relocation gaps: `COMBHS` and its
carrier can be jointly modified, the record addresses are pinned before GC,
and the pending Home deferral uses debugger RAM writes unavailable to a user
installer. The stage-42 terminal header is not invoked.
