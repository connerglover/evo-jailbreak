---
title: FlowEVO clock adapter
sidebar_position: 21
---

# FlowEVO clock adapter

FlowCE's `get_time()` and `millis()` now read the Evo guest-visible RTC and
32,768 Hz timer through the existing Phase 4 service layer. The adapter also
supplies `evo_rtc_hours()` and `evo_rtc_minutes()` for the upstream status UI.
These are native ARM calls. The firmware register identification and earlier
advancing-clock guest check are recorded in the [Phase 4 evidence](phase-4.md).

## Reproduce

```powershell
python demo/flowce/link_phase3.py --compile-all
python demo/flowce/probe_phase3_guest.py --ce-input
python demo/flowce/probe_main_link.py
```

The integrated guest probe returned an in-range hour and minute, observed a
nonzero timer value, accepted `1+1` through FlowCE `GetKey()`, evaluated it to
`2` with native Giac, and restored SmartPad. The run linked **1,260,556
bytes** at `0x00ecc3c0`; its emulator clock read `00:00` at startup. Evidence
is under ignored `.build/flowce/giac-guest-py_fgnrp/`. The main-loop audit
fell from 34 to **31** unresolved symbols with **199** objects.

The integrated run checks callability and the value range; it does not prove
the emulator's startup time matches a physical wall clock. The separate Phase
4 validator observed RTC seconds and timer ticks advancing. `millis()` wraps
with the 32-bit timer, so nearby samples should be subtracted as unsigned
ticks where wrap matters. OS clock setting is still unresolved, as are
battery, angle-mode, idle/power, and timed waits. The address-fixed image and
RAM regions remain emulator trials, not a hardware installer.
