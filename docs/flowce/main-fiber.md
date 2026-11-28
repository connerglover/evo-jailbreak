---
title: FlowEVO main-loop fiber
sidebar_position: 22
---

# FlowEVO main-loop fiber

The SmartPad callback must return to the OS between key presses, while
FlowCE's `GetKey()` blocks inside its application loop. A reusable native
fiber now saves the callback's ARM context, runs an application body on a
separate stack, yields when `GetKey()` has no key, and resumes on later
SmartPad events. When the body returns, the fiber records completion and
cannot be resumed again.

`phase3_main_fiber.c` supplies `evo_input_yield()` and start/resume/done
state. `phase3_main_fiber_entry.S` saves `r4`–`r11`, `sp`, and return PC in
the ARM calling convention. The diagnostic body in `phase3_ce_input_ui.cc`
uses the same service intended for `main1()`; it is not `main1()` yet.

## Reproduce

```powershell
python demo/flowce/link_phase3.py --compile-all
python demo/flowce/probe_phase3_guest.py --ce-input
python demo/flowce/probe_main_link.py
```

The emulator guest ran a **1,260,676-byte** image at `0x00ecc348`. It sent
`1+1` through FlowCE `GetKey()` across four callbacks, yielded five times,
resumed four times, evaluated `2` through native Giac and FlowCE answer code,
and recorded no dropped keys or damaged stack frame. A second Enter returned
from the body; the service recorded state 2 and exactly one finish. A later
key did not re-enter the finished body. SmartPad's original slot was restored
on Quit. The ignored evidence is in
`.build/flowce/giac-guest-4a802s3m/`.

The [main-loop link audit](main-link-audit.md) now has 201 objects and 30
unresolved services, down from 31 when the scheduler hook was separate. The
trial fiber stack at `0x20160000` and callback stack are not OS-reserved;
this image is emulator-only. The actual `main1()` has not linked or run.

The later [callback allocation trial](callback-allocation-lifetime.md) used a
small native callback to keep a firmware-owned 32 KiB block live across one
callback return and release it in the next callback. That supports an
OS-owned fiber design in the emulator, but the full `main1()` fiber still
needs allocation reuse, owned stack partitioning, and a safe Quit lifecycle.
