# Modular native SmartPad shell

[`deliver/MODSHEL.py`](../deliver/MODSHEL.py) installs a native SmartPad menu
from separately downloaded archived app modules. The current four examples
are [`EVAPP1.8mp2`](../deliver/EVAPP1.8mp2),
[`EVAPP2.8mp2`](../deliver/EVAPP2.8mp2),
[`EVAPP3.8mp2`](../deliver/EVAPP3.8mp2), and
[`EVAPP4.8mp2`](../deliver/EVAPP4.8mp2). The first three correspond to the
earlier C/ASM examples; the fourth computes Fibonacci 12 (`144`). The
[carrier specification](APP_FORMAT.md) defines how to build other programs.

**Status:** The earlier `HOMESH` menu was reported working on physical OS
7.1.0.4421. This newer archive-module loader has passed a complete emulator
run but has **not yet been tested on hardware**. It uses the same unreserved
4 KiB candidate RAM region and firmware-specific SmartPad callback addresses.

## Install on OS 7.1.0.4421

Back up calculator files. If `HOMESH` is still installed, run its second
cleanup pass and confirm `NATIVE 95` before trying this version.

1. Use TI Connect Evo to send any `EVAPP1.8mp2` through `EVAPP9.8mp2` files
   to **Archive**. Send `MODSHEL.py` as a Python program to **RAM**. At least
   one valid module is required.
2. Open Python and run **MODSHEL**. Expected installer output: `NATIVE 42`.
   `BAD EVAPP n`, `NO VALID APPS`, `LAYOUT MISMATCH`, or `NATIVE 0` means the
   install did not complete; stop and check the transfer and OS version.
3. Quit Python normally and open **SmartPad**. The `EVO SHELL` screen lists
   imported native apps. Use Up/Down to select and Enter to run. The samples
   return **42, 99, 42, 144**. The detail line comes from each app module.
4. Leave with SmartPad's **Y= / QUIT** key. To remove the hook, run **MODSHEL**
   again from Python; expected `NATIVE 95`. This restores the original
   SmartPad slot and clears the temporary 4 KiB code area. The archived app
   modules remain stored.

To add or replace an app, transfer its `EVAPPn.8mp2` file to Archive. If the
menu is currently installed, run MODSHEL once to remove the old menu and
again to install the newly discovered catalog. After a fresh boot, first check
whether SmartPad reverted to its usual screen. If it did, resend `MODSHEL.py`
to RAM if necessary and run it to reinstall; `NATIVE 0` means the guard did
not accept that RAM state. A short standby off/on retained the older `HOMESH`
hook on the owner's calculator; behavior after its longer loading-screen boot
has not been checked on hardware. The emulator's fresh boot removes the RAM
hook while preserving archived modules, and the same unchanged `MODSHEL.py`
rediscovered a fourth app after being resent and run.

If this hardware candidate freezes or resets, reboot. Do not repeatedly open
SmartPad when its native callback may have been overwritten. A normal fresh
boot reconstructs the original launcher table in the emulator; the physical
cold-boot result still needs observation.

## Build and validate

On the computer, install Python 3, Arm GNU Toolchain, and the compatible
MicroPython compiler in a local environment:

```powershell
python -m venv .build/mpy-env
.\.build\mpy-env\Scripts\python.exe -m pip install mpy-cross==1.12
$cross = '.build/mpy-env/Lib/site-packages/mpy_cross/mpy-cross.exe'
python tools/build_module_shell.py
python tools/pack_native_app.py payload/fibonacci.c --slot 4 --name FIBONACCI --desc 'TWELFTH TERM' --mpy-cross $cross
python tools/validate_module_shell.py --mpy-cross $cross
```

The validation provisions the supplied OS in `../ti84evo-emu`, sends three
archived modules and MODSHEL through guest USB, runs every native app with
guest keys, verifies cleanup, sends only a fourth module, boots again, and
checks that the **same** MODSHEL file discovers all four and runs Fibonacci.
It writes screenshots, states, and instruction traces under a fresh
`.build/module-shell-*` directory. The [evidence record](../evidence/module-shell.md)
links the captured interface and trace addresses.

This version does not scan ordinary Python programs or run CE `.8xp`, `.8xv`,
or `.b84` binaries. App modules are fixed slot names and must be compiled for
the Evo's ARM Thumb ABI. App code runs natively; the Python and MPY layer is
used to transfer and stage its bytes when the shell is installed.
