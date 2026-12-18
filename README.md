# TI-84 Evo native payload experiment

Guides: [documentation hub](docs/index.md) ·
[exploit and evidence](docs/EXPLOIT.md) ·
[build and install native apps](docs/building/native-apps.md) ·
[port CE apps](docs/porting/ce-apps.md) ·
[native size findings](docs/LARGE_NATIVE.md) ·
[launcher dispatch investigation](docs/LAUNCHER_HOOK.md) ·
[physical SmartPad hook test](docs/HARDWARE_LAUNCH_TEST.md) ·
[physical SmartPad drawing test](docs/HARDWARE_DRAW_TEST.md) ·
[native SmartPad app shell](docs/NATIVE_HOME_SHELL.md) ·
[modular app shell](docs/MODULE_SHELL.md) ·
[native app carrier](docs/APP_FORMAT.md).

The [FlowEVO port](demo/flowce/README.md) is a TI-84 Evo port of Tommy Bell's
FlowCE, written by Codex under Conner Glover's supervision. Its graph demo
runs an interactive native SmartPad screen using an upstream FlowCE graphics
routine and theme colors.
Its emulator trace proves native execution. A later
[upstream integration run](docs/flowce/upstream-integration.md) executes the
FlowEVO splash, Tommy Bell's answer stages, and native Giac in the emulator;
the [2D math run](docs/flowce/math-renderer.md) also renders stacked fractions
with FlowCE's original layout and drawing code. A newer
[direct-keypad diagnostic](docs/flowce/main-direct-diagnostic.md) runs upstream
`main1()` through SmartPad in the emulator: arithmetic, symbolic input, an
algebra menu action, and the original function graph have passed. This
address-fixed diagnostic now saves and restores its upstream session through
two Archive slots and returns cleanly to the original SmartPad in the
emulator. [Fresh-boot and corrupt-slot evidence](docs/flowce/session-archive-transport.md#live-upstream-sessionxw-save-and-fresh-boot-restore)
is reproducible. Its unowned trial RAM, remaining placeholder services and
absent hardware validation mean it is not a transferable full port.
The [upstream steps diagnostic](docs/flowce/steps-diagnostic.md) also reaches
the original Power-rule view through the Evo keypad, navigates to its answer,
and returns to the calculation in the emulator.
The [main-loop link audit](docs/flowce/main-link-audit.md) tracks the remaining
Evo services required to run the original FlowCE loop.
The [full-port checklist](docs/flowce/full-port-checklist.md) tracks the
remaining work and the memory/loader feasibility gates.
The [phased FlowEVO plan](docs/flowce/plan.md) includes optional
physical checks after each emulator milestone.
The [Phase 0 baseline](docs/flowce/phase-0.md) pins the v2.4 release,
captures upstream host results, and records a fresh Evo graph emulator run.
Its [parity matrix](docs/flowce/parity-matrix.md) is the comparison target.
The [Phase 1 memory and XIP probe](docs/flowce/phase-1.md) traces a
131,062-byte native image executing directly from an archived module in the
emulator; full-app memory feasibility and physical XIP remain open.

`deliver/EVOSHELL.py` is a graphical on-calculator launcher for bundled native
C and ASM apps. `deliver/NATIVE.py` is the smaller single-payload experiment.
Both target a TI-84 Evo running OS **7.1.0.4421**. The latter carries a
four-byte native Thumb payload compiled from
`payload/answer.c`. The expected result in the calculator's Python shell is
`NATIVE 42`. The Rust executable in this repository is only an emulator test
transport; it is not part of the on-calculator loader.

The C/ASM compiler runs on the computer. The transferred Python program
stages precompiled Thumb bytes and triggers a memory corruption exploit: it
redirects a function call into those bytes in SRAM. In the emulator, the guest
CPU then executes native instructions directly. The [exploit guide](docs/EXPLOIT.md)
shows the call redirection and the recorded guest instruction trace. The
calculator owner reported `NATIVE 42` on physical OS 7.1.0.4421 on
2026-11-26. That is a hardware smoke test of the minimal payload.

[`deliver/HOMESH.py`](deliver/HOMESH.py) is a newer native C menu installed
through the SmartPad home-grid entry. Unlike `EVOSHELL.py`, its menu and app
dispatch execute as ARM Thumb code after Python exits. The bundled C/ASM apps
run directly from that menu in the emulator, and the owner reported that the
menu worked on physical OS 7.1.0.4421. The [hardware report](evidence/hardware-home-shell-report.md)
records the limits of that report. Its 4 KiB SRAM code area remains an
unreserved candidate.

[`deliver/MODSHEL.py`](deliver/MODSHEL.py) builds a native SmartPad menu from
separately transferred archived `EVAPP1` through `EVAPP9` packages. Four
sample C/ASM packages are supplied. A complete [emulator run](evidence/module-shell.md)
verified guest USB transfer, archive import, native app calls, UI, cleanup,
and discovery of a newly transferred app after a fresh boot. This modular
version still needs a physical test. See the [installation guide](docs/MODULE_SHELL.md)
and [app format](docs/APP_FORMAT.md).

The guarded [`SPHOOK.py`](deliver/SPHOOK.py) probe hijacks the existing
SmartPad tile's entry callback. In the emulator, selecting SmartPad after
leaving Python ran native Thumb instructions, then opened SmartPad normally.
Running `SPHOOK` again from Python reported `NATIVE 91` and removed the hook.
The owner then reported the same two outputs on physical OS 7.1.0.4421 and
confirmed quitting Python, opening and normally quitting SmartPad between
runs. This is [user-reported hardware evidence](evidence/hardware-smartpad-report.md)
for the SmartPad callback path, without a hardware trace or memory dump. It is
not yet a separate native shell or a new tile.

The [next candidate](deliver/SPTDRAW.py) wraps SmartPad's native event
callback and draws a short blue line through the OS drawing buffer. Its
[emulator validation](evidence/smartpad-draw.md) passed. The owner reported
`NATIVE 42`, a visible blue line on the normal SmartPad screen, normal quit,
and `NATIVE 93` on physical OS 7.1.0.4421. The
[hardware report](evidence/hardware-smartpad-draw-report.md) records the
observations and limits. This verifies a small native drawing path, not a
larger native shell.

## Graphical native app shell

`EVOSHELL.py` bundles three example apps: Answer C, Ninety Nine ASM, and Sum C.
It draws an app list, moves the highlight with **Up/Down**, launches with
**Enter**, shows the native return value on screen, and exits with **Clear**.
The shell uses `ti_draw` when that add-on is installed. A fresh provision of
OS 7.1.0.4421 in the emulator reports `ImportError` for `ti_draw`, so the
single-file program uses the firmware's built-in `ti_graphics` calls as its
drawing fallback. The fallback was exercised in the emulator; the `ti_draw`
branch and physical hardware have not been tested.

To try the shell on a calculator with OS 7.1.0.4421, send
[`deliver/EVOSHELL.py`](deliver/EVOSHELL.py) to **RAM** using TI Connect Evo's
[SEND FILES flow](https://education.ti.com/en/product-resources/eguides/eguide-84-evo/evo-connect-user-guide).
Open the Python app, select **EVOSHELL**, and run it. No Rust emulator code is
needed on the calculator. This uses the same memory corruption path as the
single-payload experiment, so back up calculator files first. A hardware run
is still required before calling the shell hardware-verified.

To bundle your own freestanding C or Thumb assembly apps, edit `apps.json` or
make a JSON manifest with 1–9 entries. Each entry has a display `name` and a
`source` path relative to the manifest. Then rebuild and resend the generated
program:

```powershell
python tools/build_shell.py apps.json
# Or: python tools/build_shell.py path/to/apps.json --output deliver/MYAPPS.py
```

The same `evo_entry` calling contract and build restrictions described below
apply to every app. The launcher pages the list three apps at a time. Apps are
embedded in the generated Python file; adding one requires rebuilding and
resending that file. Only the three bundled examples were executed here.

Run the full emulator validation with:

```powershell
python tools/validate_shell.py
```

This provisions a fresh emulated calculator from the supplied 7.1 bundle,
sends the generated shell through guest USB, runs the three apps with guest
keypad input, and saves screens, states, and SRAM instruction traces under a
new `evidence/shell-run-*` directory. The recorded [menu](evidence/shell-menu.png),
[C result](evidence/shell-answer.png), [ASM result](evidence/shell-asm.png),
and [second C result](evidence/shell-sum.png) show the UI and return values.
The [trace excerpt](evidence/shell-trace-excerpt.md) identifies the native
instructions reached for each app. In the guest, `ti_system.wait_key()`
reported **25 Up**, **34 Down**, **105 Enter**, and **45 Clear**; the emulator
keypad runs matched those values.

## Try the supplied program on a calculator

1. Check **Settings → About** for OS 7.1.0.4421. This is the only OS build
   validated here. Keep a backup of calculator files before trying a heap
   corruption experiment.
2. Connect the calculator by USB-C and use [TI Connect Evo's **SEND FILES →
   SEND TO CALCULATOR** flow](https://education.ti.com/en/product-resources/eguides/eguide-84-evo/evo-connect-user-guide)
   to send `deliver/NATIVE.py` as a Python program. Choose **RAM** as the
   destination. The Python app cannot run archived programs until they are
   moved to RAM. If the site requires an OS update first, stop: this method
   has not been validated on a newer OS.
3. On the calculator, open the **Python** app, select **NATIVE**, then **RUN**.
   `LAYOUT MISMATCH` means the reclaimed block was not reused as expected; the
   script stops before changing the function's type pointer. `NATIVE 42` is the
   expected result. A reset or other error is a failed hardware test.

This delivery path uses the calculator's normal Python variable transfer and
Python app. No patched OS image, emulator binary, or debugger is required on
the device. The owner reported `NATIVE 42` on physical OS 7.1.0.4421; no
photo, hardware trace, or independent memory inspection was supplied.

## Build a C or ASM payload

Prerequisites: Python 3 and Arm GNU Toolchain (`arm-none-eabi-gcc`, `readelf`,
`nm`, and `objcopy` on `PATH`). From this repository:

```powershell
python tools/build.py payload/answer.c
python tools/build.py payload/answer.S --output deliver/ASM.py
python tools/build.py payload/sum.c --output deliver/SUM.py
```

The builder compiles one freestanding Thumb source to a raw `.text` section,
rejects relocations, requires `evo_entry` at offset zero, limits `.text` to
32 KiB in the current emulator-validated builder, and embeds it in a normal
`.py` program. The former 4 KiB check was only a builder policy, not a guest
execution boundary. For a third-party source,
export `uint32_t evo_entry(void *self, uint32_t nargs, uint32_t nkw)` from C or
`evo_entry` from assembly. The entry gets `r0=self`, `r1=nargs`, `r2=nkw`;
`r3` is scratch. Return a MicroPython object, not a plain C integer. On this
32-bit runtime, small integer `n` is `(n << 1) | 1`. The sample returns `85`,
which Python displays as `42`. Code must be position independent, use no
unresolved symbols, and supply any runtime support it needs. The generated
program is the deliverable for TI Connect Evo; the `.o` and `.bin` files are
build intermediates.

## Method and evidence

The program creates a `memoryview` over a 32-byte `bytearray`, then grows the
array. On this guest runtime the view continues to address the old buffer.
After `gc.collect()`, a newly allocated Python function occupies that buffer.
The script verifies the overlap by comparing the first word of the stale view
with `id(type(entry))`. It then uses the view to change the function's type
pointer to itself, place a Thumb trampoline in the same 32 bytes, and set the
fake type's `call` field to that trampoline. The trampoline reads the payload
bytearray's data pointer and tail-calls its Thumb code. The payload stays
reachable as a Python global.

This is an Artifice-inspired guest-file-to-native-code chain. The entry is a
Python program sent through the normal variable path; the memory safety error
is in the guest's MicroPython runtime. It does not rely on the emulator's GDB
write-memory function. [MicroPython 1.13's array object layout](https://raw.githubusercontent.com/micropython/micropython/v1.13/py/objarray.h)
and [function/type layouts](https://raw.githubusercontent.com/micropython/micropython/v1.13/py/objfun.c)
explain the offsets; observed guest behavior and the instruction trace are
the check that these layouts apply to this build. The native `.mpy` route was
not used: the guest reports `sys.implementation.mpy=773`, and ordinary imports
of `machine`, `uctypes`, `os`, `io`, and `micropython` failed in the Python app.

On a fresh emulated OS 7.1.0.4421, the generated C program was sent by the
emulator's native USB CDC/Kermit transport to the **guest firmware**, selected
in the Python app with keypad events, and run there. The [saved trace](evidence/answer-trace.txt)
records nonsecure guest instructions at `0x200f3288..0x200f328e` jumping to
`0x200f32c0: movs r0,#85; bx lr`. The [screen capture](evidence/answer-screen.png)
shows `NATIVE 42`. A separate 38-byte C payload with a loop and stack frame
also ran through the same path; its [trace](evidence/sum-trace.txt) and
[screen](evidence/sum-screen.png) were captured. The assembly source emitted
the same four bytes and its guest run also reached the two payload instructions.

The supplied `info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2` has SHA-256
`86fe1b026bbea4538511f6b3241b19c77361dfb95259d0105c941a2459953a96`.
The emulator checkout used for the run was `ti84evo-emu` commit `4955752`.
The hardware report saved under `info/tiplanet-docs/` (episode 2) photographs
the Evo-T board and identifies the Q21A-007-AE ASIC and 25Q128JVSQ flash;
it infers a 32-bit ARM processor and at least 1 MiB of RAM from the board and
free-memory readout. The supplied firmware and emulator's hardware notes
support an ARM/Thumb guest image and USB/Python paths. The board report does
not establish executable SRAM, cache behavior, or this exploit on silicon.

## Repeat the emulator validation

Place the `ti84evo-emu` checkout next to this repository. The TI OS bundle and
the saved TI-Planet pages are third-party material and are not distributed with
this repository: put your own copy of `TI84Evo_Bundle_7.1.0.4421.84b2` (SHA-256
above) at `info/os-archives/`. These commands use PowerShell:

```powershell
$emu = (Resolve-Path ../ti84evo-emu).Path
$env:CARGO_TARGET_DIR = Join-Path $emu 'target'
Push-Location $emu
cargo build --release -p evo-cli
Pop-Location
cargo build --release
python tools/build.py payload/answer.c
New-Item -ItemType Directory evidence -Force | Out-Null
& "$emu/target/release/evo-cli.exe" provision info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2 --flash-file evidence/check.flash
& "$emu/target/release/evo-jailbreak.exe" info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2 evidence/check.flash deliver/NATIVE.py NATIVE evidence/check.state
& "$emu/target/release/evo-cli.exe" run info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2 --flash-file evidence/check.flash --load-state evidence/check.state --keys 'on wait=300 right right right down down enter wait=300 enter wait=900' --max-cycles 650000000 --trace-range '20000000..20180000' --screenshot evidence/check.png
```

The `on` key returns from the calculator screen to the launcher after USB
transfer; the remaining keys select the Python app and run its first program.
The trace should show the trampoline followed by `movs r0,#85` and `bx lr` at
guest SRAM addresses. Inspect `evidence/check.png` for `NATIVE 42`.

## Limits

- The owner reported `NATIVE 42` for the minimal payload and `NATIVE 42` then
  `NATIVE 91` for the [SmartPad callback probe](docs/LAUNCHER_HOOK.md), and
  `NATIVE 42` then `NATIVE 93` plus a blue line for the SmartPad drawing probe
  on physical OS 7.1.0.4421. The owner also reported that `HOMESH` worked on
  hardware and survived a short off/on cycle; its state after the longer
  loading-screen boot is unknown. `EVOSHELL`, `MODSHEL`, and the 32 KiB payload
  remain emulator-only.
- The observed heap reuse is specific to the tested firmware and program
  shape. `LAYOUT MISMATCH` stops this script safely for a different layout;
  it is not an automatic exploit adaptation.
- This runs in the guest's nonsecure Python context. It does not bypass the
  secure world, install persistent native code, or claim support for OS 7.0.
- A C payload must follow the small MicroPython calling contract above. It
  cannot directly call libc or assume fixed RAM addresses.
