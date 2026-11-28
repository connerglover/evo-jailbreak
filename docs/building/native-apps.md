---
title: Build native Evo apps
sidebar_position: 1
---

# Build native apps for the TI-84 Evo

This is the practical SDK for this repository's **experimental SmartPad native
shell** on Evo OS **7.1.0.4421**. The compiler runs on your computer. The
calculator receives a Python installer and one or more archived app packages;
after installation, SmartPad calls the app's ARM Thumb instructions. This is
native execution through the documented [launcher hook](../LAUNCHER_HOOK.md), not
compilation or interpretation by calculator MicroPython.

## Choose the current delivery route

| Route | Build command | Calculator files | Native app contract | Status |
| --- | --- | --- | --- | --- |
| Modular SmartPad shell | `tools/pack_native_app.py` | `MODSHEL.py` in RAM; `EVAPPn.8mp2` in Archive | One standalone `.text` per slot; up to nine slots share a 3,712-byte code area | Complete guest USB/emulator test; owner reported the shell working on hardware, but individual custom apps and cold boot need checks |
| Standalone result probe | `tools/build.py` | One generated `.py` in RAM | One relocation-free `.text`, up to 32 KiB build limit | Minimal `NATIVE 42` reported on hardware; larger size is emulator evidence only |
| Bundled native home menu | `tools/build_home_shell.py` | One generated `.py` in RAM | Menu and all apps linked into one 4 KiB stage | Menu reported working on hardware; adding an app requires rebuilding |

Use the modular route for a separately transferable app. All routes are tied
to this OS build and should be treated as experimental; see
[evidence](../../evidence/module-shell.md) and [limitations](#current-limits).

## Computer setup

Install Python 3, the Arm GNU toolchain (`arm-none-eabi-gcc`, `readelf`, `nm`,
`objcopy`, and `objdump`), and TI Connect Evo. From the repository root in
PowerShell, create the compatible MPY compiler:

```powershell
python -m venv .build/mpy-v5-env
.\.build\mpy-v5-env\Scripts\python.exe -m pip install mpy-cross==1.12
$cross = '.build/mpy-v5-env/Lib/site-packages/mpy_cross/mpy-cross.exe'
arm-none-eabi-gcc --version
& $cross --version
```

The host packer checks every output for entry placement and relocations.
There is no on-calculator C compiler. `mpy-cross` generates the archived
**carrier module**, not the ARM program. Its MPY v5 bytecode must match the
guest's `sys.implementation.mpy == 773` feature set.

## Write and package a C app

Create a single `myapp.c` file:

```c
#include "evo_native.h"

evo_obj_t evo_entry(void *self, uint32_t nargs, uint32_t nkw) {
    (void)self;
    (void)nargs;
    (void)nkw;
    unsigned answer = 6u * 7u;
    return EVO_INT(answer);
}
```

Build a slot. The name and description each allow 1–15 uppercase ASCII
letters, digits, or spaces. Use a different slot number for each installed
app; an app replacement uses the same slot.

```powershell
python tools/pack_native_app.py myapp.c --slot 5 --name 'MY APP' --desc 'RETURNS 42' --mpy-cross $cross
python tools/build_module_shell.py
```

This produces `deliver/EVAPP5.8mp2` and `deliver/MODSHEL.py`. The packer
compiles with `-mcpu=cortex-m33 -mthumb -Os -ffreestanding`, extracts `.text`,
and rejects unresolved relocations. `evo_entry` must be the first symbol at
offset zero. For a worked source, see [sdk/example.c](../../sdk/example.c) and
[payload/fibonacci.c](../../payload/fibonacci.c).

## Write and package a Thumb assembly app

Use GNU Arm syntax in one `.S` file:

```asm
.syntax unified
.thumb
.text
.global evo_entry
.thumb_func
evo_entry:
    movs r0, #199       @ (99 << 1) | 1, a tagged small integer
    bx lr
```

```powershell
python tools/pack_native_app.py payload/ninety_nine.S --slot 6 --name 'NINETY NINE' --desc 'ASM DEMO' --mpy-cross $cross
```

The entry receives `self`, `nargs`, and `nkw` in `r0`, `r1`, and `r2`; the
shell calls it with zero arguments. Follow the ARM Thumb calling convention,
including callee-saved registers and stack alignment. Return a **tagged
nonnegative small integer** in `r0`, using `EVO_INT(n)` in C or `(n << 1) | 1`
in assembly. The shell currently displays a number, not a general object or
an app-owned screen. `EVO_INT(42)` returns machine word `85` (`0x55`).

## Install, run, update, and remove

1. Back up calculator files and confirm OS **7.1.0.4421** in About. If an
   earlier `HOMESH` or `MODSHEL` hook owns SmartPad, run its cleanup pass first.
2. In TI Connect Evo, send each `EVAPP1.8mp2` through `EVAPP9.8mp2` package
   you want to **Archive**. Send `deliver/MODSHEL.py` as a Python program to
   **RAM**. At least one valid `EVAPP` is required.
3. Run **MODSHEL** in the calculator's Python app. `NATIVE 42` means the
   installer accepted the modules and set the SmartPad hook. Quit Python.
4. Open **SmartPad** from the home grid. Select an app with Up/Down and press
   Enter. The C sample above should show `42`; the ASM sample shows `99`.
   Leave with **Y= / QUIT**.
5. Run **MODSHEL** again to remove the hook. `NATIVE 95` means its cleanup
   path ran. The archived `EVAPP` files remain, so delete them separately if
   you no longer want them.

To replace a package, transfer the new `EVAPPn.8mp2` to Archive. Remove the
old live menu with MODSHEL, then run it again to rediscover packages. A fresh
loading-screen boot may clear the RAM hook; first inspect SmartPad, then
reinstall if it shows the normal app. Long-off behavior of this modular shell
has not been established on a physical calculator.

## Verify before a hardware run

```powershell
python tools/validate_module_shell.py --mpy-cross $cross
arm-none-eabi-readelf -r .build/EVAPP5/payload.o
arm-none-eabi-objdump -d .build/EVAPP5/payload.o
```

The validator runs the supplied examples through guest USB, SmartPad menu
selection, native calls, cleanup, and rediscovery after reboot. It is a test
of the supplied examples and shell; it does **not** execute your new slot 5
unless the validation script is extended. For a custom app, inspect its
compiler output, then capture its menu result and guest instruction trace or
physical screen result. Keep emulator and physical results distinct.

| Message or symptom | What to check |
| --- | --- |
| Packer rejects relocations | Remove references to library functions, global data, string literals, or separate object files. This carrier copies only `.text`. |
| `evo_entry` not at offset zero | Put the function first and keep one source unit. |
| `BAD EVAPP n` | Check slot name, MPY compiler version, ABI fields, code size, and checksum; resend the module. |
| `NO VALID APPS` | Confirm at least one `EVAPPn.8mp2` is archived. |
| `LAYOUT MISMATCH` or `NATIVE 0` | Stop. The version/layout guard rejected installation. Check OS version and transfer state. |
| Native fault or reset | Treat the run as failed, restart and restore files if needed. Record which app and OS version produced it. |

## Current limits and next ABI

The ABI-1 [carrier](../APP_FORMAT.md) has no relocation table, initialized or
zeroed data, C++ constructors, libc, allocation, file access, portable
graphics/input calls, or stable OS service table. The 4 KiB candidate RAM
arena includes the menu; its usable app budget is about 2.4 KiB with the
current 1,264-byte menu. The independent 32 KiB probe does not prove that a
large archived app can run in SmartPad. Raw framebuffer and callback
addresses in `FLOWDEMO` are firmware-specific experiments, not SDK APIs.
The owner's long loading-screen boot cleared the SmartPad hook while retaining
Archive modules. The [launcher persistence investigation](../flowce/launcher-persistence-investigation.md)
traced the firmware copy that restores the original tile and showed that a
one-byte change to the OS or SmartPad firmware image is rejected at emulator
cold boot. Reinstalling the volatile hook after such a boot is currently a
manual step; an independent unsigned firmware app is not a supported SDK
output.

For an interactive or large app, the [FlowCE phased plan](../flowce/plan.md)
specifies the next image format, memory strategy, runtime, platform services,
and verification work. See [the CE porting guide](../porting/ce-apps.md) for a
source-level migration process.
The [Phase 1 XIP experiment](../flowce/phase-1.md) executed up to 131,062
archived native bytes in the emulator. It uses host-side flash address
discovery and is **not** part of this installable SDK yet.
