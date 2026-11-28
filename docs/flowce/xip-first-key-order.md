---
title: First-key interrupt ordering
sidebar_position: 58
---

# First-key interrupt ordering

The [hardware launch trial](hardware-full-image-launch-trial.md) reached the
FlowEVO splash, then cleared RAM after the first key. The emulator does not
reproduce that failure. This check asks whether its native direct reader sees
the key **before** the supplied firmware's keypad interrupt runs. It does
not require another calculator trial.

## Reproduce

Build the [current owned XIP scanner image](xip-on-interrupt-trial.md#reproduce)
with a 200,000-byte heap and direct polling. From the repository root:

```powershell
python demo/flowce/validate_xip_first_key_order.py .build/FlowCE/giac-guest-<run-id>
```

The validator requires image SHA-256
`a865bcc56d9e6b6d955708f2da7a6a09c284c83bbde9cda8d08c477740aa2871`.
It starts twice from the same saved splash and matching flash. One run stops
at firmware matrix IRQ 13 entry `0x0010e05c`; the other stops when the native
`evo_input_returns` counter first becomes one. Both runs press **5** through
the guest keypad. It also reads the CPU's stack and data-base registers in
both stopped states, checks the category 0 descriptor, and verifies that the
archived executable stayed byte-exact. Logs, states and a summary are written
to `first-key-order/` below the run directory.

## Observed result

| Event | Guest cycle | Stack evidence |
| --- | ---: | --- |
| Firmware IRQ 13 entry | 2,318,700,034 | `MSP = SP = 0x20046d20`; interrupted FlowEVO `PSP = 0x2015b6d0` |
| Native first input return | 2,318,700,637 | `PSP = SP = 0x2015b6f8`; `MSP = 0x20046d20` |

The IRQ starts **603 guest cycles before** the first key return. The FlowEVO
PSP in both states is inside the image's OS allocation stack interval
`0x201537c8..0x2015b7c8`; the firmware IRQ uses its separate MSP. `r9`
still names the allocated data at `0x200f21f0`, and the category 0 descriptor
still points eight bytes before it. Both guest runs reported zero resets.
The [machine-readable result](../../demo/flowce/evidence/flowevo-first-key-order.json)
records these values.

This rules out a simple explanation in which the emulator consumes the key
before entering the firmware's matrix interrupt. It does **not** show that
the physical interrupt runs at the same time, on the same stack, or with the
same memory state. The emulator's 1 ms scan period remains unmeasured on the
calculator, and the current 2,027,008-byte image has not been tested there.
The earlier physical images still reset after a key. The prepared
[no-key](hardware-no-key-checkpoint.md),
[ON-hook](hardware-no-on-hook-checkpoint.md), and
[IRQ 13 mask](hardware-irq13-mask-trial.md) checkpoints can separate more
causes if and when physical testing resumes.
