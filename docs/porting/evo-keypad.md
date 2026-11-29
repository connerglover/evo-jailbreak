---
title: Evo keypad for native apps
sidebar_position: 6
---

# Evo keypad for native apps

On OS 7.1.0.4421 the keypad controller is at `0x40103000`. The firmware's
nonsecure IRQ 13 handler reads eight halfword rows at offsets
`0x10, 0x12, ..., 0x1e`. Bit `c` of row `r` is set while that matrix key is
held. The BSP converts a pressed position to a scan code with
`(7 - r) * 8 + c + 1`. The ON key is a separate IRQ 0 source, not a row bit.
These locations are supported by the supplied firmware and the sibling
emulator's keypad model. Direct reads from a hijacked app have not been
verified on physical hardware.

| Key | Row | Column | FlowEVO diagnostic use |
| --- | ---: | ---: | --- |
| Enter | 6 | 0 | Submit an expression |
| `+` | 6 | 2 | Add operator |
| `0` | 3 | 0 | Digit |
| `1` | 3 | 1 | Digit |
| `2` | 4 | 1 | Digit |
| `3` | 5 | 1 | Digit |
| `(` | 4 | 4 | Grouping |
| `)` | 5 | 4 | Grouping |
| `*` | 6 | 4 | Multiply |
| X,T,θ,n | 3 | 7 | Insert context-sensitive `x` |
| x² | 2 | 4 | Square an expression |

The X/T/θ key's OS token `0xe817` overlaps the generic A–Z token range.
Map it to FlowCE's `KEY_CTRL_XTT` before the letter fallback. The
[Area form replay](../flowce/xip-application-form-key.md) caught the older
mapping in relocated guest RAM: capital `X` changed `area(x,0,1)` from
`1/2` to `abs(X)`. The fixed emulator route produces the lowercase input,
the exact `1/2`, and decimal `0.5`. This is emulator evidence; the large
image's first-key hardware RAM clear is still unresolved.

The [direct-keypad diagnostic](../flowce/main-direct-diagnostic.md) reads
47 candidate ordinary matrix positions based on 46 OS event checks and the
separately handled Y= position, plus the 2nd and alpha positions. The three
end-to-end calculations and symbolic case confirm only the subset
above, along with Right and Down for the menu/graph action. It detects a new
press after release and maps the position into
FlowCE's `GetKey()` codes. The Y= position currently maps to the observed F1
token, while the OS normally treats unshifted Y= as Quit. Its source is
[phase3_main_input.c](../../demo/flowce/phase3_main_input.c). For ordinary
SmartPad callbacks, the other branch of that file accepts OS key events
instead. An earlier callback experiment lost its hook after the first
upstream `main1()` key. The current [owned callback fiber](../flowce/owned-callback-fiber-trial.md)
yields to the OS between keys and preserves that hook in the emulator;
its first-key and longer-session behavior have not been tested on physical
hardware. On hardware, the owner reached
the large image's splash, but the first key caused a RAM reset in four
[controlled variants](../flowce/hardware-key-return-checkpoint.md). The cause
has not been isolated to direct keypad reads, an IRQ, or subsequent app code.
An [opt-in IRQ 13 isolation](../flowce/hardware-irq13-mask-trial.md) now
disables only the matrix interrupt while direct FlowEVO input runs and
restores its prior enable state on normal Quit. The original 5-key editor,
ON cancellation, and cleanup passed in the emulator. No physical result
establishes that masking IRQ 13 is safe or fixes the RAM reset.

FlowCE's graph also reads key rows while an arrow or `+`/`-` is held. The
diagnostic shim maps Evo row 7's four arrow bits directly and shifts row 6's
`+`/`-` bits into FlowCE's expected positions. It paces the scan loop with
the guest 32,768 Hz timer. The [callback graph-control replay](../flowce/callback-graph-controls.md)
checks pan, zoom, and trace movement in the full image using guest keys and
native view coordinates. This timing is a provisional adapter; physical
responsiveness and CE parity are unmeasured.

SmartPad consumes 2nd before delivering a callback event. The [stock Evo
editor replay](../flowce/os-shift-meanings.md) identified `0xe412` from
2nd+subtract as `[`, `0xe413` from 2nd+plus as `]`, `0xe40f` from
2nd+multiply as Euler `e`, and `0xe40d` from 2nd+divide as `π`.
The [two-curve replay](../flowce/callback-graph-roots.md) uses the corrected
bracket keys to enter `plot([x,x²],x)` and select the `(1,1)` crossing.
The previous adapter rendered brackets through the wrong physical keys;
the graph itself still worked. This is OS-build-specific emulator evidence,
not a general Evo token table.

The same completed-token rule applies to 2nd+0: the guest returned
`0xe03d` rather than a separate 2nd event and digit `0`. The [callback
Catalog replay](../flowce/callback-catalog.md) maps that token to FlowCE's
Catalog command, searches `sin`, evaluates `sin(0) → 0`, and quits normally.
The token still needs confirmation on OS 7.1.0.4421 hardware.

An [emulator audit of 45 shifted positions](../flowce/callback-shift-tokens.md)
found 38 tokens missing from the preceding callback adapter. The current
adapter maps 34 of them to FlowCE codes, and corrects the meaning of two
previously mapped operator tokens using the native Evo editor as reference.
The audit verifies the returned native codes, visible `Y1` insertion, and
`asin(0) → 0`; four observed completed tokens remain unmapped. Do not infer
hardware key parity or a general-purpose token table from this emulator
result.

The pinned FlowCE keyboard source makes its first Alpha press lowercase,
but the Evo callback delivers completed uppercase A–Z tokens. For example,
Alpha+1 delivered `0xe818`, which the earlier adapter displayed as `Y`.
The [implicit-conic replay](../flowce/callback-field-conic.md) showed that
`x²+Y²=4` was rejected; mapping these tokens to lowercase entered
`x²+y²=4` and drew the circle. The callback's uppercase-entry route and
physical case behavior still need separate evidence.

The later [direct modifier trial](../flowce/xip-key-modifier-trial.md)
replays selected 2nd, alpha, lock, and case changes through the guest and
checks the returned FlowCE codes. The [function-chord replay](../flowce/xip-key-chords-trial.md)
also checks seven two-key combinations against pinned FlowCE codes.
The [Alpha legend replay](../flowce/xip-alpha-legend-trial.md) checks all 26
letters and five special Alpha characters in the guest.
The [draw-time replay](../flowce/xip-draw-key-buffer-trial.md) checks that
FlowCE's native `key_latch()` retains a Down press while its menu paints.
Applications must still validate the
remaining keys, OS callback-mode modifiers, held keys, repeat, ON
cancellation, standby, and normal exit. Polling the matrix
does not supply those behaviors by itself. Do not infer that this matrix
mapping is a general keyboard SDK or safe hardware takeover.
