---
title: Statistics and linear fit in the callback build
sidebar_position: 35
---

# Statistics and linear fit in the callback build

The full FlowEVO callback image runs the original FlowCE Data and Fit
screens through the TI-84 Evo OS 7.1.0.4421 guest keypad. This is an emulator
result. The full callback image has not been tested on the owner's calculator.

## Reproduce

Build the [owned callback image](owned-callback-fiber-trial.md), run its base
validator, then run from the repository root:

```powershell
python demo/flowce/validate_callback_stats.py <evidence_dir>
python demo/flowce/package_callback_trial.py <evidence_dir>
```

The replay leaves the splash with `5`, opens More → Data, enters L1 values
`1, 2, 3, 4`, opens x statistics with **Alpha+Y=**, enters L2 values
`3, 5, 7, 9`, and chooses the original Linear fit. It checks that the
native placeholder-service counter does not increase, the XIP image stays
intact, and Quit restores SmartPad and releases its OS allocation.

## Checked result

The x-summary screen showed mean and median `2.5`, Q1 `1.5`, and Q3 `3.5`.
Python's independent statistics functions returned the same values:

![FlowEVO callback x statistics](evidence/flowevo-callback-stats-summary.png)

The original fit screen displayed `y = 2x + 1` and `r² = 1.0`. An
independent regression over the entered lists gave slope `2`, intercept
`1`, and correlation squared `1`:

![FlowEVO callback linear fit](evidence/flowevo-callback-stats-linear.png)

Normal Quit saved a CRC-valid session with 98 bytes of Giac state. After a
fresh emulator boot and **explicit scanner reinstall**, the Data screen
visibly restored both lists:

![FlowEVO callback statistics lists after fresh boot](evidence/flowevo-callback-stats-restored.png)

Selecting Linear again produced the same fit-screen pixel hash. All replay
stages reported zero guest resets. The
[compact result](../../demo/flowce/evidence/flowevo-callback-stats.json)
records the input lists, independent reference, screen hashes, session
length, service counter, and cleanup checks.

## Limits

This checks four points and one linear fit. Other fits, data types, CE
visual parity, physical statistics behavior, and automatic boot reattachment
remain unverified. Earlier direct-mode full images cleared RAM after the
first physical key; this callback result is emulator-only.
