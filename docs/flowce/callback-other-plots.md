---
title: Polar and parametric plots in the callback build
sidebar_position: 41
---

# Polar and parametric plots in the callback build

The full FlowEVO callback image reaches the original FlowCE polar and
parametric graph paths through TI-84 Evo guest keys. This is an emulator
result for OS 7.1.0.4421. The full callback image has not run on a physical
calculator.

## Reproduce

Build the [owned callback image](owned-callback-fiber-trial.md), then run:

```powershell
python demo/flowce/validate_callback_other_plots.py <evidence_dir>
```

The replay selects the original More → Other plots templates and enters
`plotpolar(2,θ)` and `plotparam([t,t²],t)`. It checks FlowCE's native graph
kind, curve counts, and parameter range 0…2π. For each plotted area, the
RGB pixels exactly match the earlier direct-mode reference screenshot when
the changing OS status icon is excluded. Blue-curve pixel counts and bounds
are checked separately. Neither path adds an unresolved native service
call. Both return through normal Quit, release their OS allocation, restore
SmartPad, and report zero guest resets.

| Input | Graph kind | Native functions | Blue plot pixels |
| --- | ---: | ---: | ---: |
| `plotpolar(2,θ)` | 2, polar | 1 | 1,146 |
| `plotparam([t,t²],t)` | 1, parametric | 2 | 388 |

![Polar circle](evidence/flowevo-callback-polar-circle.png)

![Parametric parabola](evidence/flowevo-callback-parametric-parabola.png)

The [compact result](../../demo/flowce/evidence/flowevo-callback-other-plots.json)
records native values, pixel hashes, image identity, and cleanup results.

## Limits

These are one polar and one parametric input. Other ranges, multiple
curves, discontinuities, CE visual parity, and physical keypad/display
behavior remain unverified.
