# Graphical shell native execution trace

The validator provisioned a fresh OS 7.1.0.4421 guest, sent `EVOSHELL.py` through the guest USB variable path, and selected each app with guest keypad events. The screenshots linked from the README were captured at the same save-state steps. The excerpt below is from the validator's nonsecure guest SRAM trace (`N`, addresses `0x200...`). Exact heap addresses may change between runs.

## Answer C: screen shows `Answer C: 42`

```text
  1283107571 N 200f32ac: adds r3, #1
  1283107572 N 200f32ae: bx r3
  1283107574 N 200f3370: movs r0, #85
  1283107575 N 200f3372: bx lr
```

## Ninety Nine ASM: screen shows `Ninety Nine ASM: 99`

```text
  1478701300 N 200f32ac: adds r3, #1
  1478701301 N 200f32ae: bx r3
  1478701303 N 200f3390: movs r0, #199
  1478701304 N 200f3392: bx lr
```

## Sum C: screen shows `Sum C: 42`

```text
  1658701466 N 200f33c4: ldr r0, [sp, #4]
  1658701467 N 200f33c6: lsls r0, r0, #1
  1658701468 N 200f33c8: udiv r0, r0, r3
  1658701472 N 200f33cc: lsls r0, r0, #1
  1658701473 N 200f33ce: orr.w r0, r0, #1
```

The emulator trace proves its guest CPU executed Thumb instructions from SRAM. It does not establish that the physical TI-84 Evo permits the same execution.
