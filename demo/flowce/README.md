# FlowEVO: native FlowCE port for the TI-84 Evo

FlowEVO is a TI-84 Evo port of Tommy Bell's FlowCE, written by Codex under
the supervision of Conner Glover. FlowCE itself is based on Bernard Parisse's
KhiCAS. The pinned upstream code and its GPL license remain identified below.

The [full-port checklist](../../docs/flowce/full-port-checklist.md) maps the remaining loader,
runtime, platform, feature, and validation work for 1:1 FlowCE behavior.
The [phased plan](../../docs/flowce/plan.md) sequences it with optional hardware
checks after each phase.
The [Phase 0 baseline](../../docs/flowce/phase-0.md),
[parity matrix](../../docs/flowce/parity-matrix.md), and
[CE-to-Evo porting guide](../../docs/porting/ce-apps.md) now anchor the full
port. The [native app SDK](../../docs/building/native-apps.md) covers the
currently runnable small-app format.

The [Phase 4 service probe](../../docs/flowce/phase-4.md) adds a native
Paper-theme screen and tested Up/Down/Enter handling through the archive
loader; storage, full keyboard, and hardware checks remain open.
The [Phase 5 workflow probe](../../docs/flowce/phase-5.md) adds native
expression editing and in-RAM history. It visibly reports that Giac is not
linked, so it does not evaluate expressions or save sessions.
The [Phase 6 theme probe](../../docs/flowce/phase-6.md) carries all 24 color
slots from each of the nine pinned FlowCE themes, applies eight to that
native screen, and tests MODE cycling in the guest.
The [calculator test guide](../../docs/flowce/hardware-test-guide.md) and
`python demo/flowce/prepare_hardware_kit.py` package the current physical
candidates by phase, with hashes and cleanup instructions.

**Result:** `deliver/FLOWDEMO.py` installs an interactive native graph screen
behind the Evo's SmartPad tile. It uses FlowCE's unmodified `mix16` graphics
routine and colors extracted from FlowCE's Paper theme. The graphing, Evo
framebuffer adapter, font, and key handling are new porting glue. The emulator
ran this screen through SmartPad and captured the original FlowCE routine's
ARM Thumb instructions. The calculator owner later
[reported the graph checklist passing on hardware](../../docs/flowce/hardware-results-2026-11-26.md).
This is a graph-screen slice, **not the FlowCE CAS**.

## Try the native graph demo on OS 7.1.0.4421

The loader uses the archived module layout already verified for the modular
shell. Leave the four sample `EVAPP1.8mp2` through `EVAPP4.8mp2` modules in
Archive; transfer them from `deliver/` if absent. They are required by this
demo's installer, although the graph does not execute those example apps.
If `MODSHEL` or `HOMESH` currently owns SmartPad, run that program's second
cleanup pass first and confirm `NATIVE 95`.

1. Send [`deliver/FLOWDEMO.py`](../../deliver/FLOWDEMO.py) to calculator RAM
   as a Python program using TI Connect Evo.
2. Run **FLOWDEMO** in Python. Expected `NATIVE 42`. `LAYOUT MISMATCH` or
   `NATIVE 0` means installation did not complete.
3. Quit Python and open **SmartPad**. The `FLOWCE GRAPH` screen should show a
   parabola. Up/Down chooses `X2`, `X3`, or `ABS X`; Enter advances the trace
   cursor. The `X` and `Y` numbers change with the cursor.
4. Leave using SmartPad's **Y= / QUIT** softkey. Run **FLOWDEMO** a second time
   from Python for `NATIVE 95`, which restores SmartPad's original callback.

This is a hardware candidate. The callback addresses and 4 KiB RAM arena are
specific to the tested OS. A short power off retains the earlier native shell
on the owner's device; what happens after a longer loading-screen boot remains
unknown. The graph demo itself has not been physically checked.

## Build and emulator validation

From the repository root, with Python 3, Arm GNU Toolchain, Rust/Cargo, the
supplied OS bundle, and sibling `../ti84evo-emu` checkout:

```powershell
python demo/flowce/build_graph_demo.py
python demo/flowce/validate_graph_demo.py
```

The build fetches the pinned FlowCE source, extracts its original `mix16` and
Paper theme RGB values, compiles the 1,561-byte native event callback, and
creates the transfer-ready `FLOWDEMO.py`. The validator sends all four
archived modules and the demo through guest USB, installs it, opens SmartPad,
changes curves, moves the trace cursor, and checks the second-run cleanup.
The [evidence record](evidence/native-graph-report.md) includes screenshots,
trace locations, and the transfer-file checksum. This derivative demo includes
FlowCE's [GPL-3.0 license](LICENSE.FlowCE); the original source remains at
the pinned [upstream commit](https://github.com/tommyb3ll/FlowCE/tree/68cddf63227fac3e17b571a43ff8aa2b22cc1839).

## What a full FlowCE port still needs

FlowCE's Giac-based CAS, math editor, menu system, step-by-step solutions,
storage, and CE-specific platform code are not in this demo. The published
CE application is measured in megabytes, while the current SmartPad shell
has a 4 KiB native arena. A full port needs a larger executable/data loader,
ARM builds of the Giac dependencies, replacements for CE OS and GraphX calls,
input and persistence work, and physical validation. The graph screen tests
only the display and event seam, plus one genuine upstream graphics routine.

## Earlier isolated graphics routine probe

Before this graph screen, I ran one original FlowCE graphics routine,
`mix16`, as native Thumb code through the Evo Python exploit in the emulator.
That earlier probe did **not** run the FlowCE application. The published
package targets the TI-84 Plus CE's eZ80 environment and cannot be passed to
the current Evo loader unchanged.

## Reproduce the probe

Requirements: Python 3, Arm GNU Toolchain (`arm-none-eabi-gcc` and binutils),
Rust/Cargo, the OS 7.1.0.4421 bundle in this repository, and a sibling
`../ti84evo-emu` checkout. From the repository root:

```powershell
python demo/flowce/inspect.py
python demo/flowce/build.py
python demo/flowce/validate.py
```

`inspect.py` downloads the published `FlowCE.b84` into ignored `.build/flowce`
and checks its SHA-256. `build.py` fetches
[FlowCE source](https://github.com/tommyb3ll/FlowCE) at commit
`68cddf63227fac3e17b571a43ff8aa2b22cc1839`, extracts its unmodified
`mix16` function from `src/ui_gfx.c`, wraps it in this project's `evo_entry`
contract, and creates `.build/flowce/FLOWMIX.py`. The source and generated
binary stay in `.build/`, outside the committed demo. FlowCE is GPL-3.0-or-later;
see its [license](https://github.com/tommyb3ll/FlowCE/blob/68cddf63227fac3e17b571a43ff8aa2b22cc1839/LICENSE).

`validate.py` provisions a fresh emulated Evo, sends `FLOWMIX.py` through
guest USB as a RAM Python program, runs it through the Python app, and saves
the screenshot and nonsecure SRAM trace in a new `.build/flowce/run-*` folder.
The wrapper passes volatile colors `0x0000` and `0x7fff` with fade factor
`128` to FlowCE's routine, so the compiler cannot replace the calculation
with a constant. FlowCE's routine computes `0x3def`, or `15855`. The
[captured screen](evidence/mix16-screen.png) shows `NATIVE 15855`; the
[trace excerpt](evidence/mix16-trace.md) records its Thumb bit extraction and
multiplication instructions executing in guest SRAM. This is a native ARM
port of a **single FlowCE function**, not an emulator of eZ80 instructions.

## Why the complete app did not run

The published package at the time of this probe had SHA-256
`29742c781b3a4b0add5fb1bd575c2cecd33a1f7d12aadf3aae907eba30557d20`.
Its `METADATA` declares `bundle_target_device:84CE`; the ZIP contains 43
`AppIns*.8xv` chunks totaling **2,801,838 uncompressed bytes** and a CE
installer. The first chunk has the `**TI83F*` signature. The Evo loader
accepts relocation-free **ARM Thumb** `.text` up to 32 KiB per app and
does not provide CE app installation or eZ80 execution. Renaming the package
or putting its bytes into `bytearray` would not change their instruction set.

I also tried compiling upstream code for ARM. `src/main.cc` stopped at the
CEdev-only `debug.h` include. Compiling `src/ui_gfx.c` in its host mode did
produce an ARM object, but `arm-none-eabi-size` reported **5369 bytes of
`.text`, 30 bytes of `.data`, and 78,572 bytes of `.bss`**; `readelf` reported
84 `.text` relocations, including calls to `memcpy`, `malloc`, and `free`.
That object does not meet the present loader's single-section, no-relocation
contract. FlowCE also uses Giac, CEdev/GraphX, CE filesystem and keypad APIs,
and CE-specific hardware addresses. A full port needs an ARM build, runtime
and graphics/file/input replacements, a larger code/data loader, and
hardware testing. This demo establishes none of those full-app pieces.

The compile checks above can be repeated after `build.py` fetches the pinned
source (the main file also needs its pinned Giac submodule):

```powershell
git -C .build/FlowCE submodule update --init --depth 1
Push-Location .build/FlowCE
arm-none-eabi-g++ -std=c++14 -mcpu=cortex-m33 -mthumb -Os -fno-rtti -fno-exceptions -DTICE -DFLOWCE -DMP_16BIT -I src -I ustl -I src/tommath -c src/main.cc -o ../flowce/flowce-main-arm.o
arm-none-eabi-gcc -mcpu=cortex-m33 -mthumb -Os -ffreestanding -I src -c src/ui_gfx.c -o ../flowce/flowce-ui-gfx-arm.o
arm-none-eabi-size ../flowce/flowce-ui-gfx-arm.o
arm-none-eabi-readelf -r ../flowce/flowce-ui-gfx-arm.o
Pop-Location
```

If you want to try the **routine probe** on an OS 7.1.0.4421 calculator,
transfer the generated `.build/flowce/FLOWMIX.py` to RAM and run `FLOWMIX`
from the Python app. The expected result is `NATIVE 15855`, but physical
execution remains unverified. See the [native app install guide](../../docs/building/native-apps.md)
for the experimental loader's precautions.
