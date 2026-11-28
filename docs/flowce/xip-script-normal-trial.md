---
title: Explicit normal command from a script
sidebar_position: 53
---

# Explicit normal command from a script

The earlier [core math replay](xip-core-math-parity.md) simplified a rational
expression through ordinary evaluation. It did not run the explicit
`normal(...)` command from the pinned host corpus. This guest replay sends
`normal((X^2-1)/(X-1))` as a downloaded FlowEVO text script and selects it
through the original **File → Run script** menu.

The [validator](../../demo/flowce/validate_xip_script_normal.py) packages
the exact text as `NORMAL.py`, transfers its inert MPY carrier through guest
USB, verifies the Archive record and CRC, and starts the existing OS-owned
native XIP image. Selecting the script increases its named-file read count
by two. The [instruction trace](../../demo/flowce/evidence/flowevo-script-normal-native-trace.log)
enters the relocated FlowCE `do_run()` at `0x00e4d588`. The original answer
view displays **`X+1`**:

![FlowEVO answer to the native normal command](evidence/flowevo-script-normal.png)

The pinned host reference is `x+1`, equal after the calculator's uppercase
variable convention. The [report](../../demo/flowce/evidence/flowevo-script-normal.json)
records the exact script, carrier and image hashes, answer-screen hash, native
entry address, zero guest resets, and the unchanged XIP image. The script
created a new equation record as the original answer path saved the displayed
result; the post-run `last_named_id` therefore refers to that equation,
not to the script that the File menu read. The recorded preceding console
input row, `(2+3)*2`, came from the saved starting state; the script adds an
answer row without a new input row.

Normal Quit returned the category-0 handle count from 700 to 699, cleared
the active allocation slot, and restored usual SmartPad. This confirms
release of **one** FlowEVO allocation after the extra script and equation
records; it is not a claim that all 699 remaining handles belong to FlowEVO.

## Reproduce

From the repository root, using the OS 7.1.0.4421 owned XIP scanner run
described in [the core math trial](xip-core-math-parity.md#reproduce):

```powershell
python demo/flowce/validate_xip_script_normal.py `
  .build/flowce/giac-guest-<run-id>
```

The script transfer and native calculation were verified only in the
emulator. The physical full-image launcher still clears RAM at the first
splash key, so this does not establish calculator execution of the explicit
command or broader script compatibility. A separate
[multi-line trial](xip-script-multiline-trial.md) covers two line endings and
one parser error; broader programs, error behavior, and CE visual comparison
remain open.
