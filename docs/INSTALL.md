# Install and run on a TI-84 Evo

For the native SmartPad menu with separately downloadable C/ASM apps, follow
the [modular shell installation guide](MODULE_SHELL.md). The procedure below
covers the older bundled `EVOSHELL.py` Python launcher.

The ready-to-transfer graphical shell is
[`deliver/EVOSHELL.py`](../deliver/EVOSHELL.py). It bundles the three example
C/ASM apps listed in [`apps.json`](../apps.json). This procedure targets
**OS 7.1.0.4421**. The file is a calculator Python program; the Rust emulator
sender is not installed on the calculator.

## Before transferring

1. On the calculator, check **Settings → About** for OS 7.1.0.4421. This is
   the only OS build exercised in the emulator. An OS update can change the
   runtime layout, so do not use a different build as a confirmed match.
2. Back up calculator files. The loader deliberately writes through a stale
   memory view; a failed run may reset the calculator or disturb its Python
   session.
3. Keep the supplied `EVOSHELL.py` unchanged for a first run. Custom apps can
   be added later using the [SDK guide](SDK.md).

## Transfer and launch

1. Connect the TI-84 Evo to a computer by USB-C. Open
   [TI Connect Evo](https://education.ti.com/en/product-resources/eguides/eguide-84-evo/evo-connect-user-guide)
   in a compatible browser and connect to the calculator.
2. Choose **Send Files → Send to Calculator**, select
   `deliver/EVOSHELL.py`, and send it as a Python program to **RAM**. If the
   transfer tool offers an OS update before sending, stop and check the OS
   version again; this build has no validation on a newer OS.
3. On the calculator, open the **Python** app, select **EVOSHELL**, and run it.
   The menu shows Answer C, Ninety Nine ASM, and Sum C. Use **Up/Down** to
   select, **Enter** to run, and **Clear** to exit.

The expected status after each example app is `Answer C: 42`,
`Ninety Nine ASM: 99`, and `Sum C: 42`. The shell first tries `ti_draw`; if
that add-on is unavailable, it draws through the firmware's built-in
`ti_graphics` module. The fallback is the path tested in the emulator.

## If it does not run

| Observation | Meaning and next step |
| --- | --- |
| `LAYOUT MISMATCH` | The stale view did not overlap the expected function object. Stop; this run did not reach the native call. Record the exact OS version. |
| Import or drawing error | The UI module behavior differs from the tested guest. Record the message and OS version. |
| Reset, freeze, or unexpected value | Treat this as a failed hardware test. Restart the calculator and restore files from backup if needed. |
| Python app cannot find the program | Confirm the transfer completed and that the Python program is in RAM. |

To remove the shell, delete the `EVOSHELL` Python program using the
calculator's file manager or TI Connect Evo. A restart clears volatile state
from the attempted run. This is a transferred Python file, not an OS patch.

**Hardware status:** the steps above use TI's normal file-transfer and Python
app paths, but nobody has yet reported a successful run of this loader on a
physical calculator in this repository. The [exploit guide](EXPLOIT.md)
separates emulator evidence from hardware assumptions.

## Reproduce the emulator check

With Python 3, Rust/Cargo, the Arm GNU Toolchain, and a sibling
`../ti84evo-emu` checkout available, run from this repository:

```powershell
python tools/validate_shell.py
```

The script provisions the supplied 7.1 bundle, rebuilds the shell, transfers
it through guest USB, presses keys in the guest, and saves screens and traces
under `evidence/shell-run-*`. It checks that each example's native Thumb
instruction appears in the guest SRAM trace. The checked-in
[screens](../evidence/shell-menu.png) and
[trace excerpt](../evidence/shell-trace-excerpt.md) are from a completed run.
