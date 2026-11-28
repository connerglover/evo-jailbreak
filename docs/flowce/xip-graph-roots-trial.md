---
title: Graph zeros and local minimum
sidebar_position: 50
---

# Graph zeros and local minimum

This replay checks the pinned FlowCE v2.4 graph's original **Points** menu
with `x²−1`. It runs the same 2,027,008-byte FlowEVO image as the other
owned-memory XIP trials on Evo OS 7.1.0.4421. The script sends calculator
keys to the emulator's guest, rather than calling the graph analysis from
the host.

## Reproduce

Build and validate the [owned XIP scanner image](xip-on-interrupt-trial.md#reproduce)
with a 200,000-byte heap, direct polling, and no OOM trial. Then run:

```powershell
python demo/flowce/validate_xip_graph_roots.py .build/FlowCE/giac-guest-<run-id>
```

The command starts from the guest's saved answer screen, enters `x²−1` with
the X/T/θ key, opens **Graph**, then **Points**. It separately selects every
detected point and follows the last branch through normal Quit. It records
screens, guest states, flash copies, and `graph-roots-verify.json` in the run
directory.

## Observed guest behavior

The original [Points menu](evidence/flowevo-graph-roots-points.png) initially
shows the left zero and minimum. Moving down one more row
[scrolls to the right zero](evidence/flowevo-graph-roots-scroll.png); it was
below the first visible page, not absent from the result. Selecting each row
gave these [left zero](evidence/flowevo-graph-roots-zero-left.png),
[minimum](evidence/flowevo-graph-roots-minimum.png), and
[right zero](evidence/flowevo-graph-roots-zero-right.png) trace screens:

| Point | Native coordinate | Native kind bits | Trace x | Displayed name |
| --- | --- | --- | --- | --- |
| Left zero | `(-1, 0)` | `1` | `-1` | Zero |
| Minimum | `(0, -1)` | `10` | `0` | Local min |
| Right zero | `(1, 0)` | `1` | `1` | Zero |

The validator reads the upstream graph's `NK` count and `K_` point array from
the guest's relocated data. It requires exactly those three sorted points,
checks the native trace mode and x coordinate after each selection, compares
all seven reviewed screen hashes, and checks that no additional placeholder
service was called. The executable Archive image remained byte-exact. Every
stage reported zero guest-requested resets; the final Quit restored normal
SmartPad and released the OS allocation. The tested image SHA-256 was
`a865bcc56d9e6b6d955708f2da7a6a09c284c83bbde9cda8d08c477740aa2871`.
The [recorded result](../../demo/flowce/evidence/flowevo-graph-roots.json)
includes the three native point entries and all checked screen hashes.

This extends the earlier [graph-tools replay](xip-graph-tools-trial.md), which
checked the tangent, one minimum, area, and derivative of `x²+1`. It covers
one polynomial and three key-point selections. CE screen appearance, broader
functions, numerical accuracy near repeated or non-polynomial roots, and the
full-image first-key failure reported on physical hardware remain open.
