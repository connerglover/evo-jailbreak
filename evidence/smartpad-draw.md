# Native SmartPad drawing, emulator evidence

Run `python tools/validate_smartpad_draw.py` with the supplied OS 7.1.0.4421
bundle and sibling emulator checkout. It builds
[`payload/smartpad_draw_probe.S`](../payload/smartpad_draw_probe.S), sends the
generated Python program through guest USB, enters Python by guest keys, and
installs a 64-byte guarded SmartPad event callback and app record in OS RAM.
The native payload is 176 bytes, SHA-256
`005cc59061b7905f581d45e4a80be49bf41197e5530ae5a3abcb027b81995988`.

The callback tail-calls SmartPad's original event handler, then writes 32
blue RGB565 pixels and marker 31. The guest CPU trace reaches the callback at
`0x2009c780`, its original-handler `blx`, the `strh.w` pixel loop, and marker
store. The [SmartPad screenshot](smartpad-draw-screen.png) shows the blue line
at screen coordinates `(10..41, 40)` while the normal SmartPad screen and
**QUIT** button remain usable. There were no guest resets. GDB reads after
the screenshot found `0x001f001f` in the OS drawing buffer at `0x20073c14`
and the blue first and last pixels in the LCD framebuffer at `0x20049310`
and `0x2004cd30` (`0xffff001f` in each word).

An earlier direct write to the LCD framebuffer at `0x20049310` executed but
did not persist on screen. A breakpoint immediately after the callback saw
`0x001f001f` there. A guest-write watchpoint then stopped at BSP PC
`0x00154f50` as it replaced the first pixel with `0xffff`. That routine reads
from the OS drawing buffer and copies into the rotated LCD buffer. The
revised probe writes the drawing buffer at `0x20073c14`, so the firmware's
normal copy presents the line. This address mapping was established in the
emulator; physical LCD behavior is still untested for this probe.

After quitting SmartPad and reopening Python, the second run displayed
[`NATIVE 93`](smartpad-draw-cleanup.png). The validator checked that the
SmartPad launcher slot returned to `0x00674390` and the marker was zeroed.

This is a native drawing primitive reached through SmartPad's event path in
the emulator. The owner subsequently reported the same outputs, visible blue
line, and normal SmartPad quit on physical OS 7.1.0.4421; see the
[hardware report](hardware-smartpad-draw-report.md). It is **not yet a menu
or a third-party app loader**.
