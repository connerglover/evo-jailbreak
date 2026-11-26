# FlowCE `mix16` guest instruction excerpt

FlowCE `src/ui_gfx.c` at commit `68cddf63227fac3e17b571a43ff8aa2b22cc1839`
supplied the `mix16` function. The demo wrapper compiled it into 104 bytes of
Thumb `.text`; `validate.py` transferred the generated Python loader through
guest USB and ran it from the OS 7.1.0.4421 Python app. `N` denotes the
nonsecure guest trace; exact SRAM addresses may vary between runs.

```text
854014292 N 200f3398: ldrh.w r2, [sp, #2]
854014293 N 200f339c: ubfx r0, r3, #10, #5
854014294 N 200f33a0: ldr r5, [sp, #4]
854014295 N 200f33a2: ubfx r1, r2, #10, #5
854014296 N 200f33a6: subs r1, r1, r0
854014297 N 200f33a8: muls r1, r5, r1
...
854014314 N 200f33de: lsls r0, r0, #1
854014315 N 200f33e0: orr.w r0, r0, #1
854014316 N 200f33e4: add sp, #8
854014317 N 200f33e6: pop {r4, r5, r6, pc}
```

The paired [screen capture](mix16-screen.png) shows `NATIVE 15855`. This
proves only this native routine's emulated guest execution; it does not show
FlowCE's CAS or a physical calculator running.
