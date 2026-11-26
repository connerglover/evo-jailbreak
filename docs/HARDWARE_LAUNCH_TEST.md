# Physical launcher callback test (OS 7.1.0.4421)

This test uses [`deliver/SPHOOK.py`](../deliver/SPHOOK.py), a 1,942-byte Python
program containing a 168-byte native Thumb payload. The exact transferred
file's SHA-256 is
`81c1500978eb8c109ff447baf30168425c32b08c7a28943eb09641dd88589a55`.
It tests whether native instructions can run when you select the existing
**SmartPad** home tile *after leaving the Python app*. It hijacks SmartPad's
launcher callback but does not add a tile or install a separate app.

The complete two-run sequence passed in the emulator with the supplied OS
7.1.0.4421 bundle. The calculator owner also reported the expected two outputs
and confirmed normal SmartPad entry and quit between runs on physical
7.1.0.4421 hardware. See the [hardware report](../evidence/hardware-smartpad-report.md).
The program changes a fixed SRAM callback pointer and 64 bytes in the Python
app's RAM metadata area. A reset or freeze is possible; a power cycle should
restore the original OS RAM state. Back up calculator files before trying it.

## On the calculator

1. Confirm **Settings → About** shows **7.1.0.4421**. Do not use this exact
   build on another OS version.
2. Send `deliver/SPHOOK.py` as a Python program to **RAM** with TI Connect Evo.
3. Open **Python**, select **SPHOOK**, and run it. Record the exact output.
   `NATIVE 42` means the installer ran and its layout guards passed.
4. Quit the Python app through its normal **Quit Python App?** confirmation.
   From the home grid, select **SmartPad**. Its usual start screen should
   open. Press the physical key below the on-screen **QUIT** label (the
   `Y=` key in the emulator) to return to the home grid.
5. Open **Python** again, select **SPHOOK**, and run it a second time.
   `NATIVE 91` means the SmartPad tile called the native Thumb callback.
   The second run restores SmartPad's original table entry and clears the
   temporary SRAM callback and record.

`NATIVE 0` means a layout or marker check failed; do not repeat the test in
the same boot. If the calculator freezes, resets, or behaves unexpectedly,
restart it and report the point where that happened. A normal reboot clears
this volatile hook as well.

Please report the OS version, both exact outputs, whether SmartPad's usual
start screen opened and quit normally, and any reset or freeze. Photos of the
two outputs would make the hardware evidence easier to audit.

## Build and emulator validation

From the repository root, with Python 3, Rust/Cargo, Arm GNU Toolchain, and
sibling `../ti84evo-emu`:

```powershell
python tools/build.py payload/smartpad_hook.S --output deliver/SPHOOK.py
python tools/validate_smartpad_hook.py
```

The validator provisions a fresh emulated calculator, sends the generated
program through guest USB, runs it twice with guest keys, and checks `NATIVE
42`, callback execution at `0x2009c780`, marker 91, normal SmartPad display,
and removal of the hook. See the [investigation](LAUNCHER_HOOK.md) and
[recorded evidence](../evidence/smartpad-hook.md) for the firmware
addresses and limits.
