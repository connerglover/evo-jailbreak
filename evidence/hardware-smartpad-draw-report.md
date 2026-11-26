# Physical SmartPad drawing report, OS 7.1.0.4421

On 2026-11-26, the calculator owner reported that the two-run
[`deliver/SPTDRAW.py`](../deliver/SPTDRAW.py) test worked on the previously
confirmed OS **7.1.0.4421** TI-84 Evo. In a follow-up, the owner confirmed
all three expected observations: the first Python run displayed `NATIVE 42`,
SmartPad displayed the blue line and quit normally, and the second Python run
displayed `NATIVE 93`.

The first output follows the installer path that checks the original launcher
slot and 64 zero bytes before installing the event callback. The native event
callback chains SmartPad's original handler, writes blue RGB565 pixels into
the OS drawing buffer, and stores marker 31. The second run returns 93 only
after seeing that marker, then restores the original launcher slot and clears
the temporary area. These code paths, paired with the observed line and
normal SmartPad use, support native event callback execution and drawing on
this physical calculator. Cleanup is inferred from the second run's code;
hardware RAM was not independently read.

This is a user report. No photograph, hardware instruction trace, memory
dump, longer stability test, or independent reproduction was supplied. The
[emulator trace and screenshot](smartpad-draw.md) show the exact guest
instructions, pixel writes, and cleanup checks. This report does not
establish a larger native shell or arbitrary third-party app loading.
