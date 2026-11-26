# Physical native SmartPad menu report

On 2026-11-26, the calculator owner reported that the first native SmartPad
menu, [`deliver/HOMESH.py`](../deliver/HOMESH.py), **"works perfectly"** on the
same TI-84 Evo previously identified as OS 7.1.0.4421. The preceding test
instructions called for installing it from Python, opening the SmartPad tile,
running the C/ASM examples, quitting, and running the second cleanup pass.
The owner's reply confirms success in general but did not itemize each output,
provide a photograph, or capture a hardware trace. The exact emulator
sequence and results are in [native-home-shell.md](native-home-shell.md).

The owner also reported that a short off/on cycle retained the SmartPad
hijack. After a longer period off, the calculator instead showed a loading
screen. The owner has not yet checked SmartPad after that loading screen, so
cold-boot persistence on hardware is **unknown**. In the emulator, a fresh
boot reconstructs the launcher table and removes the RAM hook. This is why
the new modular shell stores app packages in Archive and reinstalls its native
hook when its Python launcher is run after a cold boot.

These observations apply to `HOMESH`, not to the newer `MODSHEL` archive-module
loader, which has only been tested in the emulator so far.
