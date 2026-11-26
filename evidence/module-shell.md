# Archived native app module emulator validation

`python tools/validate_module_shell.py --mpy-cross <MicroPython-v1.12-mpy-cross>`
passed on 2026-11-26 with the supplied OS 7.1.0.4421 bundle. The tested
[`MODSHEL.py`](../deliver/MODSHEL.py) transfer file is 8,993 bytes, SHA-256
`e0370f348d721390cb586df6d32148d3748b085e054b0d40a3b4eb0ca4322123`.
The linked native menu is 1,264 bytes. The four `.8mp2` modules were generated
from their C/ASM sources, transferred to Archive through the guest USB path,
and imported by the Python installer. The Rust sender is a host test transport,
not on-calculator code.

The first run installed three modules. `NATIVE 42` appeared, the SmartPad
launcher slot became `0x2009c7a0`, the catalog at `0x200abe80` held magic
`0x31564f45` and count 3, and the tail guard word remained `0xa5a5a5a5`.
After leaving Python, selecting SmartPad executed native code at
`0x200ab000`; the [captured menu](module-shell-menu.png) showed the archived
app names. Guest key presses reached each app's native entry:

| App | First traced Thumb instruction | Result |
| --- | --- | ---: |
| Answer C | `0x200ab4f0: movs r0, #85` | 42 |
| Ninety Nine ASM | `0x200ab4f4: movs r0, #199` | 99 |
| Sum C | `0x200ab4f8: movs r3, #0` | 42 |

The second MODSHEL run returned `NATIVE 95`, restored SmartPad's original
`0x00674390` slot, and cleared the catalog. The validator then transferred
**only** `EVAPP4.8mp2` using the same flash file and booted the guest afresh.
It resent the byte-identical MODSHEL program, whose next install discovered
all four archived modules. The menu's catalog count was 4; selecting the
fourth app reached `0x200ab520: movs r3, #12` and displayed
[`RESULT: 144`](module-shell-fibonacci.png). The final MODSHEL run also
restored the original SmartPad slot and cleared the catalog. Every guest run
reported zero resets. The raw states, screenshots and trace text from this
run are under `.build/module-shell-gr5cq867/`; rerunning the validator makes
a new directory.

This validates a persistent **app package** path and native multi-app
execution in the emulator. It does not establish automatic native hook
installation at physical cold boot. The owner has confirmed the earlier
single-file `HOMESH` menu works on hardware, but has not yet tested MODSHEL
or the `.8mp2` carrier on this calculator.
