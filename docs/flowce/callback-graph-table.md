---
title: Graph tables in the callback build
sidebar_position: 40
---

# Graph tables in the callback build

The full FlowEVO callback image opens the original FlowCE graph table for
one function and for two plotted curves. This is an emulator result using
TI-84 Evo OS 7.1.0.4421; the full callback image has not been run on
physical hardware.

## Reproduce

Build the [owned callback image](owned-callback-fiber-trial.md), then run:

```powershell
python demo/flowce/validate_callback_graph_table.py <evidence_dir>
```

The replay enters `x²+1` through the guest keypad, opens Graph and its
Table action, presses Down to move from x=−4…4 to x=0…8, and presses Up
to restore the first page. It repeats the sequence with
`plot([x,x²],x)`, entered through SmartPad's shifted bracket tokens.
The validator reads FlowCE's native table-cell array from each saved guest
state and compares every displayed value to independent integer arithmetic.
It also checks that the screen changed on Down and returned to the original
pixels on Up. Both branches leave the table, quit normally, release their
OS allocation, and restore SmartPad. No additional placeholder native
service was called, and every guest stage reported zero resets.

| Input | Columns | First row | First row after Down |
| --- | --- | --- | --- |
| `x²+1` | x, y | −4, 17 | 0, 1 |
| `plot([x,x²],x)` | x, y₁, y₂ | −4, −4, 16 | 0, 0, 0 |

![One-curve table](evidence/flowevo-callback-table-one.png)

![One-curve table after Down](evidence/flowevo-callback-table-one-scrolled.png)

![Two-curve table](evidence/flowevo-callback-table-two.png)

![Two-curve table after Down](evidence/flowevo-callback-table-two-scrolled.png)

The [compact result](../../demo/flowce/evidence/flowevo-callback-graph-table.json)
records all nine rows on each page, screen hashes, image identity, and
cleanup results.

## Limits

These are two integer-valued examples. Fractional steps, parameterized
curves, undefined values, larger function counts, CE visual parity, and
physical keypad/display timing remain unverified.
