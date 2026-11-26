# SmartPad event callback, emulator evidence

`python tools/validate_smartpad_event.py` provisions a fresh OS 7.1.0.4421
guest, sends a generated `SPTEVT.py` through guest USB, and runs a two-pass
Python test with a SmartPad visit between passes. The native payload comes
from [`payload/smartpad_event_probe.S`](../payload/smartpad_event_probe.S).
It uses the same guarded 64-byte candidate area as `SPHOOK`, but redirects
SmartPad's **second** callback at record offset `+12`. Its first and third
callbacks remain the original firmware functions.

At the first SmartPad event, the nonsecure guest CPU executed:

```text
1575879182 N 2009c780: ldr r2, [r0]
1575879183 N 2009c782: ldr r3, [pc, #8]
1575879184 N 2009c784: str r2, [r3]
1575879185 N 2009c786: ldr r3, [pc, #8]
1575879186 N 2009c788: bx r3
```

The wrapper saved the first event word at `0x2009c798`, then tail-called
SmartPad's original event handler `0x006743dd` with `r0` and `r1` intact. The
normal [SmartPad start screen](smartpad-event-screen.png) appeared with zero
guest resets. At the end of the SmartPad visit, the recorded event word was
`0x00000102`. Quitting SmartPad, reopening Python, and running the probe again
showed [`NATIVE 92`](smartpad-event-cleanup.png). The validator independently
read the restored `0x00674390` launcher slot and cleared marker via GDB.

A separate breakpoint at `0x006743dc` in the original firmware event handler
showed an event pointer in `r0` (`0x2009a970` in that run), another guest RAM
pointer in `r1`, and the first event word `0x200a0002`. The handler begins
with `ldrb r2,[r0]`, confirming it reads an event type from the pointed-to
record. The exact event structure and output contract remain unmapped.

This probe establishes an emulator execution path for native SmartPad input
handling. It has **not** been run on physical hardware and does not implement
a native menu, app loader, or persistent allocation.
