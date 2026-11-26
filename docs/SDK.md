# Minimal native payload SDK

This is the **small, tested contract** for building apps that the graphical
shell can call. It consists of [`sdk/evo_native.h`](../sdk/evo_native.h), a
[C example](../sdk/example.c), the existing C/ASM builders, and the manifest
format. It targets TI-84 Evo OS **7.1.0.4421**. The owner reported the
minimal `NATIVE.py` payload running on physical hardware; this SDK example
and graphical shell have only been tested in the emulator.

The Arm GNU compiler runs **on the computer**. The resulting `.text` bytes
are copied into the generated calculator Python file without translation.
At runtime, the Python loader stages those bytes, corrupts a function call
target, and branches into the native payload. The emulated guest CPU executes
the compiled Thumb instructions directly. `evo_native.h` describes the entry
signature and observed return-value representation; it is not a MicroPython
execution layer or a wrapper around TI OS services. The current SDK is
deliberately narrow: it gives an emulator-verified native entry point and
tagged integer return, not a general OS API or a proven hardware app format.

## Build one app

Install Python 3 and Arm GNU Toolchain commands `arm-none-eabi-gcc`,
`arm-none-eabi-readelf`, `arm-none-eabi-nm`, `arm-none-eabi-objcopy`, and
`arm-none-eabi-objdump` on `PATH`. From this repository:

```powershell
python tools/build.py sdk/example.c --output deliver/SDKDEMO.py
```

The builder compiles a single `.c` or `.S` file for Cortex-M33 Thumb, checks
that `evo_entry` starts at offset zero in `.text`, rejects relocations, and
embeds the raw `.text` bytes in a Python loader. The output name should be
short enough to appear as a calculator program; the shell builder enforces an
eight-character ASCII stem. `SDKDEMO.py` is a standalone program that should
print `NATIVE 42` when its guest execution succeeds.

The SDK example was built and sent through the emulated guest USB path. Its
[screen capture](../evidence/sdk-example.png) shows `NATIVE 42`, and the guest
SRAM trace reached `movs r0,#85; bx lr` at `0x200f32c0`. This validates the
header and example in the emulator; it is not a physical calculator test.

To repeat that SDK example run with a sibling `../ti84evo-emu` checkout,
use PowerShell from the repository root. The first command builds the Rust
sender and emulator CLI as well as checking the bundled shell:

```powershell
python tools/validate_shell.py
python tools/build.py sdk/example.c --output .build/SDKDEMO.py
$emu = (Resolve-Path ../ti84evo-emu).Path
$bundle = 'info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2'
& "$emu/target/release/evo-cli.exe" provision $bundle --flash-file .build/sdk.flash
& "$emu/target/release/evo-jailbreak.exe" $bundle .build/sdk.flash .build/SDKDEMO.py SDKDEMO .build/sdk-sent.state
& "$emu/target/release/evo-cli.exe" run $bundle --flash-file .build/sdk.flash --load-state .build/sdk-sent.state --keys 'on wait=300 right right right down down enter wait=300 enter wait=900' --max-cycles 650000000 --trace-range '20000000..20180000' --screenshot .build/sdk-screen.png
```

## C entry point

```c
#include "evo_native.h"

evo_obj_t evo_entry(void *self, uint32_t nargs, uint32_t nkw) {
    (void)self;
    (void)nargs;
    (void)nkw;
    return EVO_INT(42);
}
```

The builder adds `sdk/` to the compiler include path. The shell invokes
`entry()` with no Python arguments. At the native entry, `r0` holds the
function object, `r1` and `r2` hold zero argument counts, and `r3` has been
used by the trampoline. Preserve the normal Arm Thumb calling convention if
you use other registers or the stack. Return an encoded MicroPython object in
`r0`, **not** a plain C integer: `EVO_INT(42)` returns the tagged word `85`,
which the tested Python runtime displays as `42`. The header exposes only
this small-integer helper. Keep results within the 32-bit signed small-int
range (`-2^30` through `2^30-1`); only nonnegative examples have been run in
the emulator. The tag representation is described by
[MicroPython's object header](https://raw.githubusercontent.com/micropython/micropython/v1.13/py/obj.h).

## Thumb assembly entry point

```asm
.syntax unified
.thumb
.text
.global evo_entry
.thumb_func
evo_entry:
    movs r0, #199    @ tagged Python integer 99
    bx lr
```

The runnable source is [`payload/ninety_nine.S`](../payload/ninety_nine.S).
Use `python tools/build.py payload/ninety_nine.S --output deliver/ASM.py`
for a standalone loader.

## Add apps to the graphical shell

Create a manifest beside your source paths, for example `my-apps.json` in
the repository root:

```json
{
  "apps": [
    {"name": "My C app", "source": "sdk/example.c"},
    {"name": "Ninety Nine", "source": "payload/ninety_nine.S"}
  ]
}
```

Then build a single transfer-ready shell file:

```powershell
python tools/build_shell.py my-apps.json --output deliver/MYAPPS.py
```

Transfer `deliver/MYAPPS.py` to RAM and run **MYAPPS** in the Python app as
described in the [installation guide](INSTALL.md). Source paths are relative
to the manifest. The builder permits 1–9 apps, display names of 1–20
printable ASCII characters, at most 32 KiB of `.text` per app, and at most
32 KiB of combined payload bytes. Those are build limits, **not** proof that
every size works on the calculator. The list displays three apps per page;
Up/Down and Enter select and run them. Apps are embedded in the `.py`, so
adding one requires rebuilding and resending the shell.

## Current boundaries

- Code must be self-contained and position independent. The builder copies
  only `.text`, rejects relocation records, and does not link libc, libgcc,
  startup code, `.data`, or `.bss`. Avoid external function calls and global
  data that need initialization.
- The SDK does not expose TI OS calls, display functions, memory allocation,
  files, or Python object construction beyond the tagged small integer.
- A native fault can reset the guest. First verify a new source with
  `python tools/build.py ...`, then run the resulting loader in an emulator
  or bundle it and run `python tools/validate_shell.py` for the supplied
  examples. The latter validator always uses `apps.json`.
- The exploit assumes the tested OS layout and executable SRAM. The owner's
  physical `NATIVE 42` report supports the minimal payload path; the
  [mechanism and evidence](EXPLOIT.md) do not establish hardware success for
  arbitrary SDK apps.
- The [large-payload probe](LARGE_NATIVE.md) shows that the old 4 KiB cap was
  artificial. The current shell does not create a home-screen app tile or
  stream unlimited code from storage.

## Native SmartPad menu SDK

The newer [native SmartPad menu](NATIVE_HOME_SHELL.md) compiles the menu and
each manifest source into a single Thumb image. It accepts the same
`evo_entry(void *self, uint32_t nargs, uint32_t nkw)` symbol in each `.c` or
`.S` source, and calls it with three zero arguments. Return a tagged
**nonnegative** small integer using `EVO_INT(value)`; the menu decodes and
prints the number. The on-device menu does not execute Python between key
presses. Source files may include `evo_native.h` from `sdk/`.

```powershell
python tools/build_home_shell.py apps.json --output deliver/HOMESH.py
python tools/validate_home_shell.py
```

For this menu, display names must use 1–20 ASCII letters, digits or spaces.
The builder links 1–9 source files, rejects extra allocated sections, and
limits the complete menu and app image to the currently tested 4 KiB arena.
Apps may use ordinary C calls and constant data resolved at link time, but
there is no libc, dynamic allocation, file API, or documented OS service
table. The combined sample image is 1,100 bytes. The menu and multi-app calls
passed in the emulator, and the owner reported that the menu worked on
physical OS 7.1.0.4421. The [hardware report](../evidence/hardware-home-shell-report.md)
does not include individual app outputs or a cold-boot check. The older
`build_shell.py` above builds a Python UI and has different size and runtime
constraints.

## Separately transferable native apps

The [modular SmartPad shell](MODULE_SHELL.md) accepts archived `EVAPP1` through
`EVAPP9` packages without rebuilding its `MODSHEL.py` installer. Compile a
freestanding `evo_entry` C or Thumb assembly source on the computer and use
`tools/pack_native_app.py` to create one `.8mp2` package. The
[carrier specification](APP_FORMAT.md) defines the metadata, tagged return
value, bounds, and future converter target. Its transfer, native dispatch,
and app rediscovery have passed in the emulator; this version has not yet run
on physical hardware.
