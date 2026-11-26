# Graphical shell native execution trace

The validator provisioned a fresh OS 7.1.0.4421 guest, sent `EVOSHELL.py` through the guest USB variable path, and selected each app with guest keypad events. The screenshots linked from the README were captured at the same save-state steps. The excerpt below is from the validator's nonsecure guest SRAM trace (`N`, addresses `0x200...`). Exact heap addresses may change between runs.

## Answer C: screen shows `Answer C: 42`

```text
  1283107564 N 200f329c: adds r3, #1
  1283107565 N 200f329e: bx r3
  1283107567 N 200f3360: movs r0, #85
  1283107568 N 200f3362: bx lr
```

## Ninety Nine ASM: screen shows `Ninety Nine ASM: 99`

```text
  1478701272 N 200f329c: adds r3, #1
  1478701273 N 200f329e: bx r3
  1478701275 N 200f3380: movs r0, #199
  1478701276 N 200f3382: bx lr
```

## Sum C: screen shows `Sum C: 42`

```text
  1658701438 N 200f33b4: ldr r0, [sp, #4]
  1658701439 N 200f33b6: lsls r0, r0, #1
  1658701440 N 200f33b8: udiv r0, r0, r3
  1658701444 N 200f33bc: lsls r0, r0, #1
  1658701445 N 200f33be: orr.w r0, r0, #1
```

The emulator trace proves its guest CPU executed Thumb instructions from SRAM. It does not establish that the physical TI-84 Evo permits the same execution.
