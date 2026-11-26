# 32 KiB shell payload: guest instruction excerpt

The one-app `LONGSH.py` was sent through guest USB to OS 7.1.0.4421. The
guest keypad selected its `Long jump` entry. The `.text` payload was exactly
32,768 bytes; its tail is at offset `0x7ffc`.

```text
  1660003561 N 20104210: b.w 0x2010c20c
  1660003563 N 2010c20c: movs r0, #85
  1660003564 N 2010c20e: bx lr
```

`0x2010c20c - 0x20104210 = 0x7ffc`. The `N` marker is the emulator's
nonsecure guest instruction trace. The [screen](large32-screen.png) shows
`Long jump: 42`. This is emulator evidence; physical hardware is untested.
