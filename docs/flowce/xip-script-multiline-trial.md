---
title: Multi-line script and parser behavior
sidebar_position: 54
---

# Multi-line script and parser behavior

The pinned standard FlowCE v2.4 steps build retains **File → Run script**.
Its `run_script()` reads the entire file and calls native `do_run()` once.
This emulator trial checks a multi-line script delivered through the Evo
guest's USB receiver and Archive, including LF and Windows CRLF line endings.

```text
a:=2;
b:=3;
a+b
```

The semicolons separate statements. The `.py` filename is the FlowCE File
menu's script convention; the calculator executes the text with native Giac,
not MicroPython. The transport module is inert and is never imported by the
calculator's Python runtime.

## Result

The [validator](../../demo/flowce/validate_xip_script_multiline.py) sent LF
and CRLF versions as separate `FEVN` records. In each case, an independent
Archive parser recovered the exact original bytes, including line endings.
The original File menu read the record twice and displayed **`2, 3, 5`**
through the FlowCE answer view:

![FlowEVO multi-line result](evidence/flowevo-script-multiline-result.png)

The [native trace](../../demo/flowce/evidence/flowevo-script-multiline-native-trace.log)
enters relocated `do_run()` at `0x00e4d588` for the LF case. Both line-ending
variants produced the same screen pixels, then normal Quit released one OS
allocation and reopened usual SmartPad. The executable XIP bytes stayed
unchanged and every guest stage reported zero resets.

A control file without semicolons returned a Giac **Bad Argument Type** error:

![Giac error from a script without separators](evidence/flowevo-script-multiline-error.png)

After that error, direct `1+1` returned `2`; normal Quit again released the
allocation and restored SmartPad. The [record](../../demo/flowce/evidence/flowevo-script-multiline.json)
contains the three exact script byte strings, carrier hashes, console rows,
read counts, screen hashes, and allocation states. This tests parser behavior
for these inputs; it does not establish every Giac script syntax or match a
captured CE screen.

## Reproduce

Build the OS-owned XIP scanner image with a 200 KB heap as described in the
[memory trial](xip-memory-pressure-trial.md#reproduce-the-200-kb-result).
Use its printed run directory:

```powershell
python demo/flowce/validate_xip_script_multiline.py `
  .build/flowce/giac-guest-<run-id>
```

The validator writes source files as bytes, so Windows text-mode newline
conversion cannot change the LF control. It sends each carrier through guest
USB, launches the original File menu, checks the displayed result and error
recovery, and requires native Quit and usual SmartPad. This remains an
**emulator-only** result. The physical full image has reached the splash but
cleared RAM on its first key press; multi-line script execution on hardware
is therefore unverified.
