# Physical SmartPad drawing test (OS 7.1.0.4421)

This follow-up checks whether SmartPad's native event callback can draw into
the calculator's OS drawing buffer. Use the exact
[`deliver/SPTDRAW.py`](../deliver/SPTDRAW.py) file (1,974 bytes, SHA-256
`233a4f626d11114721344abcd8839679b376ed924a54a61a327ed490126aec16`).
Its 176-byte Thumb payload is built from
[`payload/smartpad_draw_probe.S`](../payload/smartpad_draw_probe.S).

The complete sequence passed in the emulator with OS 7.1.0.4421. The event
and drawing callbacks were also reported working on physical OS 7.1.0.4421:
`NATIVE 42`, the blue line on SmartPad's normal screen, normal quit, and
`NATIVE 93`. See the [hardware report](../evidence/hardware-smartpad-draw-report.md).
This writes a guarded 64-byte OS RAM area, changes SmartPad's launcher slot,
and draws a short blue line. Back up calculator files first; a reset or freeze
is possible. Use this file only with OS **7.1.0.4421**.

1. Confirm the earlier `SPHOOK` test has finished its second run and SmartPad
   opens normally. Send `SPTDRAW.py` as a Python program to **RAM**.
2. In Python, run **SPTDRAW**. The expected installer result is `NATIVE 42`.
3. Quit Python through its normal confirmation and open **SmartPad** from the
   home grid. Its ordinary start screen should appear with a thin blue line
   near the upper left, roughly from `(10,40)` to `(41,40)`. Use **QUIT** to
   return to the home grid.
4. Reopen Python and run **SPTDRAW** a second time. The expected result is
   `NATIVE 93`; this run restores the original SmartPad launcher entry and
   clears the temporary callback area.

Please report both exact `NATIVE` outputs, whether the blue line appeared,
whether SmartPad otherwise opened and quit normally, and any reset or freeze.
If the first run shows `NATIVE 0` or the calculator behaves unexpectedly,
stop and reboot. If the second run shows `NATIVE 0`, reboot before any further
probe. A blue line is the important drawing observation: `NATIVE 93` alone
shows the callback reached its marker store, not that the screen presented
the pixels.

To rebuild and repeat the emulator check from the repository root:

```powershell
python tools/build.py payload/smartpad_draw_probe.S --output deliver/SPTDRAW.py
python tools/validate_smartpad_draw.py
```

The [emulator evidence](../evidence/smartpad-draw.md) includes the native
trace, screenshot, drawing-buffer and LCD pixel reads, and cleanup checks.
