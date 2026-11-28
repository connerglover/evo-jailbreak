---
title: Real-number formats and signs
sidebar_position: 5
---

# Real-number formats and signs

FlowCE's CE matrix importer receives `real_t` values from CE OS functions.
Its pinned `dfc2s()` inspects the first byte to find the CE sign and special
number type, then tries to express an ordinary value as a fraction. The Evo
port's ARM overlay represents `real_t` as **IEEE binary64**. Those byte layouts
are different. A direct reuse of the CE byte inspection caused an archived
Evo `-1.5` matrix cell to fall back to `-1.500000` while `+1.5` became `3/2`.

The [ARM overlay](../../demo/flowce/probe_upstream_ui.py) now handles ordinary
binary64 values numerically: it tests `x < 0`, passes the absolute value to
the existing fraction search, and restores the sign in the result. The pinned
CE implementation remains in the non-ARM branch. The [negative replay](../flowce/xip-native-os-matrix-trial.md)
then imported `-1.5` as `-3/2`; the positive control still imported `1.5`
as `3/2`. Both passed Giac evaluation, a fresh emulator boot and zero-reset
guest checks. These are OS 7.1.0.4421 emulator results, not calculator tests.

## Boundary between three formats

| Format | Where it appears | Current bridge |
| --- | --- | --- |
| CE `real_t` | Pinned FlowCE's original `file.cc` | Original CE-specific branch kept for reference; not a native Evo format |
| Evo matrix tokens | OS-created archived matrix | [Read-only parser](../flowce/xip-native-os-matrix-trial.md) accepts observed signed integers and packed-decimal cells |
| ARM binary64 | FlowEVO matrix adapter and Newlib calculations | Numeric sign and fraction conversion; OS tokens are decoded before this boundary |

The OS matrix decoder has only been checked for the observed integer and
packed-decimal forms. The upstream importer stores each converted value in a
`float` before rendering its text, so precision can be lost even when the
archived token contains more digits. The guest USB export of
`1.234567890123456` already returned `1.2345678901234` in the
[decimal probe](../flowce/xip-os-matrix-conversion.md). Neither path promises
exact round trips for arbitrary real values, special CE number types, or
matrix writes back to the Evo OS.

When porting another CE program, decode each Evo OS value at a typed boundary
and test positive, negative, zero, integer and fractional cases. Do not infer
a sign or type by indexing a binary64 value as though it were CE `real_t`.
The [matrix trial](../flowce/xip-native-os-matrix-trial.md#reproduce) gives
repeatable guest commands and retained results for these cases.
