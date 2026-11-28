---
title: FlowEVO statistics screen trial
sidebar_position: 41
---

# FlowEVO statistics screen trial

The published FlowCE v2.4 steps profile includes `WITH_STATS`. The pinned
[`focus_stats.cc`](https://github.com/tommyb3ll/FlowCE/blob/e84a621858cbcefb2637d165f119f9157f02df24/src/focus_stats.cc)
implements the two-column data editor and x/y summary screens using Giac.
This trial drives those original screens with the Evo guest keypad and
checks the output against an independent host calculation. It does not use
a simulated statistics implementation.

## Reproduce

Build the [OS-owned XIP image](xip-archive-named-trial.md#reproduce) first.
From the repository root:

```powershell
python demo/flowce/validate_xip_stats.py .build/flowce/giac-guest-<run-id>
```

The validator starts from the post-calculation snapshot, opens **More →
Statistics**, enters `1`, `2`, `3`, and `4` into x/L1 through calculator
keys, then opens the **x stats** tab. It compares both screenshots with
pinned emulator fixtures, checks that the full XIP image is unchanged, and
compares the count of placeholder OS-service calls before and after.

## Observed result

The original data editor displayed all four x values:

![FlowEVO statistics data editor with 1 through 4](evidence/flowevo-stats-data.png)

The x summary displayed **n = 4**, **mean = 2.5**, **sum = 10**, **Q1 =
1.5**, **median = 2.5**, **Q3 = 3.5**, **sample SD = 1.29099**, and
**population SD = 1.11803**, alongside the box plot:

![FlowEVO x statistics summary and box plot](evidence/flowevo-stats-summary.png)

Python's independent `statistics` functions give the corresponding values
`2.5`, `10`, `1.5`, `2.5`, `3.5`, `1.2909944487358056`, and
`1.118033988749895`. The guest placeholder-service counter stayed at
**59**, the emulator reported zero resets, and the archived executable did
not change. The [machine-readable record](../../demo/flowce/evidence/flowevo-xip-stats.json)
contains the fixture hashes and host values.

## Limits

This is an emulator-only four-value case. It does not establish CE pixel
parity or hardware execution of the full image. y/L2 editing, two-variable
fits, plots, probability distributions, inverse functions, intervals,
tests, data-file persistence, edge cases, and long sessions remain to be
validated. The screenshot fixtures pin this exact UI and emulator build;
future intentional UI changes require a reviewed fixture update.
