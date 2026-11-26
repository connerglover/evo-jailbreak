# Native SmartPad app shell (OS 7.1.0.4421)

[`deliver/HOMESH.py`](../deliver/HOMESH.py) installs a native Thumb menu in
SmartPad's existing home-grid entry. The menu itself is compiled from C, and
its sample apps are compiled from C and assembly on the computer. Python is
used only to deliver the bytes and trigger the already demonstrated native
call redirection. The calculator does not run a C compiler or Rust program.

The owner reported that this menu works on a physical Evo with OS 7.1.0.4421.
The [hardware report](../evidence/hardware-home-shell-report.md) records the
scope of that report and the unresolved longer power-off case. The menu
uses `0x200ab000..0x200abfff`, which was zero and survived the tested app
sequence in the emulator. No OS allocation or reservation for this region has
been found. The installer's zero guard avoids overwriting an already occupied
region at installation time; it cannot prove future hardware use of that RAM.

## Physical test

Back up calculator files and use only OS **7.1.0.4421**. Finish any previous
`SPHOOK` or `SPTDRAW` test with its second cleanup run first.

1. Send `deliver/HOMESH.py` to calculator **RAM** as a Python program using
   TI Connect Evo. Open Python and run **HOMESH**. Expected: `NATIVE 42`.
2. Quit Python normally. Open **SmartPad** from the home grid. A `NATIVE APPS`
   menu should appear over its usual status bar.
3. Press **Enter** on Answer C: `RESULT: 42`. Press **Down**, **Enter** on
   Ninety Nine ASM: `RESULT: 99`. Press **Down**, **Enter** on Sum C:
   `RESULT: 42`. Up/Down select apps; lists longer than three page by three.
4. Use SmartPad's **Y= / QUIT** softkey to leave. Reopen Python and run
   **HOMESH** a second time. Expected: `NATIVE 95`; this restores SmartPad's
   original launcher slot and clears the temporary native code and metadata.

If the first run returns `NATIVE 0`, the installer guard rejected the current
RAM state. Reboot before retrying. If the menu freezes, resets, displays
incorrectly, or the second run returns `NATIVE 0`, reboot; do not keep opening
SmartPad with a possibly damaged callback. A fresh boot removes this RAM-only
hook in the emulator; its behavior after the calculator's longer loading-screen
boot is unknown.

## Build a bundled C/ASM app set

Install Python 3 and Arm GNU Toolchain on the computer. `apps.json` lists 1–9
sources with display names. Source paths are relative to the manifest. Each
source must export `evo_entry`, accept the signature in [the SDK](building/native-apps.md), and
return a tagged nonnegative small integer (`(value << 1) | 1`). The builder
renames each entry while linking; app sources can call their own internal
functions and use constant data. The complete native menu plus all apps must
fit 4 KiB. There is no dynamic app loading from calculator storage yet.

```powershell
python tools/build_home_shell.py apps.json --output deliver/HOMESH.py
python tools/validate_home_shell.py
```

The first command prints the native stage size and transfer-file SHA-256. The
second provisions the supplied OS bundle in `../ti84evo-emu`, transfers the
Python file through guest USB, uses guest keys to install it, opens SmartPad,
runs all three sample apps, and invokes the second-run cleanup. It saves
states, screenshots and instruction traces under `.build/home-shell-*`.
`tools/validate_smartpad_arena.py` separately tests the guarded 4 KiB arena
across Python exit and SmartPad entry.

## Evidence and limits

The [emulator record](../evidence/native-home-shell.md) includes guest
instruction addresses, rendered screen, app results and cleanup assertions.
The original SmartPad callback and drawing path are supported by the owner's
[launcher](../evidence/hardware-smartpad-report.md) and
[drawing](../evidence/hardware-smartpad-draw-report.md) reports. The owner also
reported the full menu working, without individual result values, a hardware
trace, or a cold-boot check. The RAM region has no documented reservation.
This is a temporary hijack of SmartPad, not a new OS application tile or an
OS-supported install format. For separately transferred apps, see the
[modular shell](MODULE_SHELL.md).
