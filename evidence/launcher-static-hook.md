# Volatile Python-tile callback, emulator evidence

Run `python tools/validate_static_hook.py` to reproduce this with the supplied
OS 7.1.0.4421 bundle. The generated Python file was sent through guest USB;
guest keys ran it, quit Python, selected Python from the home grid, and ran it
again. The 168-byte native payload's SHA-256 is
`6f9e7fd2866142c7be64eed33c92138d6235d38135dcb5520e544360e5b997d8`.

The first run printed `NATIVE 42` and set the Python dispatch slot
`0x200a75d8` to a guarded record at `0x2009c7a0`. Quitting Python produced
`resets: 0`; the slot and record remained intact. Selecting the Python home
tile then produced this nonsecure guest CPU trace:

```text
1576003751 N 2009c780: movs r0, #91
1576003752 N 2009c782: ldr r2, [pc, #8]
1576003753 N 2009c784: str r0, [r2]
1576003754 N 2009c786: ldr r3, [pc, #8]
1576003755 N 2009c788: bx r3
```

The callback stored 91 at `0x2009c798` and chained to the firmware's original
Python first callback. The [reentry screen](launcher-static-reentry.png) is
the ordinary Python file manager, not a crashed or replacement UI. Running
the same program again printed [`NATIVE 91`](launcher-static-second.png). The
second run restored the slot to `0x00647e6c` and cleared the marker to zero;
there were no system resets in these steps.

This is emulator evidence for a volatile hook on an existing tile. The
64-byte candidate area in OS RAM has not been established as a supported
reservation, and no physical launcher hook test has been reported yet.
