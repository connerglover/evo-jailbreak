---
title: Idle status refresh
sidebar_position: 46
---

# Idle status refresh

The direct SmartPad keypad loop now calls the pinned FlowCE `focus_idle()`
path after about five seconds without a key, then copies its framebuffer to
the Evo display. This restores the original status strip's opportunity to
refresh while the app waits. The upstream CE loop calls `focus_idle()` after
roughly 5.1 seconds of polling. The Evo diagnostic uses the guest's 32,768 Hz
timer and a wrap-safe elapsed-time check; it samples the timer every 4,096
empty keypad polls.

## Reproduce

Build the direct, OS-owned XIP image with the flags in the
[RTC trial](xip-rtc-set-trial.md#reproduce), then run:

```powershell
python demo/flowce/validate_pic_owned_data.py .build/flowce/giac-guest-<run-id>
python demo/flowce/validate_xip_idle_status.py .build/flowce/giac-guest-<run-id>
```

The [guest replay](../../demo/flowce/validate_xip_idle_status.py) starts
from the original FlowCE editor after three calculations, waits seven
seconds, and reads the native idle callback and key-return counters from
OS-owned RAM. It then presses **5**, checks the returned code, and uses the
original **2nd+MODE** Quit path from the nonempty editor. The replay requires
the SmartPad restore marker, its original callback address, one released OS
handle, and zero guest resets in each stage.

The [checked record](../../demo/flowce/evidence/flowevo-idle-status.json)
pins image SHA-256 `38c1cd7381b3ddc84e2bbd0e5a7dd4ea4878c7992ba32df8f4674bcacf041c6b`.
It observed idle calls `0 → 1`, key returns `17 → 18`, code `53` for **5**,
and OS handle count `695 → 694` on Quit. The 2,026,024-byte image archived
at `0x00e115a0`; its mutable OS allocation was 431,112 bytes. The normal
15-stage startup, math, menu, graph, and owned-memory checks also passed.

This demonstrates the idle callback ran in the emulator. The wait was less
than one clock minute, so it does not prove that a changed minute becomes
visible or that an Evo battery level is read. `evo_battery_level()` remains
a placeholder. Physical direct polling and the full-image first-key path
are unproven; earlier hardware variants reset RAM on their first key.
