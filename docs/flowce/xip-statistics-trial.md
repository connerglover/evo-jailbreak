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
keys, then opens the **x stats** tab. It also enters y/L2 values `3`, `5`,
`7`, and `9` and selects the original **fit → Linear** card. It compares
the screens with pinned emulator fixtures, checks that the full XIP image
is unchanged, and compares placeholder OS-service calls before and after.

## Observed result

The original data editor displayed all four x values:

![FlowEVO statistics data editor with 1 through 4](evidence/flowevo-stats-data.png)

The x summary displayed **n = 4**, **mean = 2.5**, **sum = 10**, **Q1 =
1.5**, **median = 2.5**, **Q3 = 3.5**, **sample SD = 1.29099**, and
**population SD = 1.11803**, alongside the box plot:

![FlowEVO x statistics summary and box plot](evidence/flowevo-stats-summary.png)

The two-column editor accepted the pairs `(1,3)`, `(2,5)`, `(3,7)`, and
`(4,9)`, and the original linear-fit screen displayed **y = 2x + 1** with
**r = 1.0** and **r² = 1.0**:

![FlowEVO x and y data pairs for linear regression](evidence/flowevo-stats-pairs.png)

![FlowEVO linear fit y equals 2x plus 1](evidence/flowevo-stats-linear.png)

Python's independent `statistics` functions give the summary values
`2.5`, `10`, `1.5`, `2.5`, `3.5`, `1.2909944487358056`, and
`1.118033988749895`; `linear_regression` gives slope 2 and intercept 1.
The guest placeholder-service counter stayed at
**59**, the emulator reported zero resets, and the archived executable did
not change. The [machine-readable record](../../demo/flowce/evidence/flowevo-xip-stats.json)
contains the fixture hashes and host values.

## Limits

This is an emulator-only four-pair case. It does not establish CE pixel
parity or hardware execution of the full image. Other fits, plots, wider
probability cases, intervals, tests, data-file persistence, edge cases, and long sessions remain to be
validated. The screenshot fixtures pin this exact UI and emulator build;
future intentional UI changes require a reviewed fixture update.
