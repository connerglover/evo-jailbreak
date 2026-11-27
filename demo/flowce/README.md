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

The [upstream main-loop diagnostic](../../docs/flowce/main-direct-diagnostic.md)
now runs original FlowCE `main1()` through the guest SmartPad tile in the
emulator. It has evaluated arithmetic and symbolic expressions, used the
original Factor menu action, and drawn `X^2+1` through upstream graph code.
The [session RAM diagnostic](../../docs/flowce/session-ram-diagnostic.md)
also runs the original save/load functions through the guest File menu.
The later [live Archive trial](../../docs/flowce/session-archive-transport.md#live-upstream-sessionxw-save-and-fresh-boot-restore)
saves the upstream session from `main1()`, restores it after a fresh emulator
boot, and falls back to the older valid slot when the newest record is
corrupted. This remains an address-fixed emulator experiment with unowned
trial RAM and placeholder services. It is not the hardware installation
package or a 1:1 release.
The [upstream steps diagnostic](../../docs/flowce/steps-diagnostic.md) reaches
the original Power-rule views for `d/dX X²` and `∫X² dX` through the guest
keypad, then verifies answer navigation and return in the emulator. The
[full-double investigation](../../docs/flowce/full-double-integration.md)
records the Giac pointer and trial-stack fixes required for the integral.

The [Phase 4 service probe](../../docs/flowce/phase-4.md) adds a native
Paper-theme screen and tested Up/Down/Enter handling through the archive
loader; storage and full keyboard remain open. The owner later reported its
physical checklist passing.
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
unknown. The owner later reported the graph demo's [physical checklist
passing](../../docs/flowce/hardware-results-2026-11-26.md); that report does
not cover the larger upstream `main1()` diagnostic.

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

The `FLOWDEMO` graph screen below contains one upstream graphics routine, not
the full FlowCE app. Later [large guest probes](../../docs/flowce/upstream-integration.md)
run native Giac, answer code, the splash, and a
[2D renderer/editor slice](../../docs/flowce/math-renderer.md). All 22
top-level C++ units now [cross-compile](../../docs/flowce/startup-storage-seams.md),
and a diagnostic `main1()` loop now runs in the emulator. Durable sessions,
safe lifecycle and memory ownership, and full feature parity remain open.
The large image is address-fixed in emulator Archive and is not a tested
hardware installer.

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

## Original single-routine probe boundary

The published package at the time of this probe had SHA-256
`29742c781b3a4b0add5fb1bd575c2cecd33a1f7d12aadf3aae907eba30557d20`.
Its `METADATA` declares `bundle_target_device:84CE`; the ZIP contains 43
`AppIns*.8xv` chunks totaling **2,801,838 uncompressed bytes** and a CE
installer. The first chunk has the `**TI83F*` signature. The earlier
small-app Evo loader accepted relocation-free **ARM Thumb** `.text` up to
32 KiB per app and did not provide CE app installation or eZ80 execution.
Renaming the package
or putting its bytes into `bytearray` would not change their instruction set.

The first ARM compile attempt stopped at a CEdev-only header. Later disposable
overlays resolved that initial compile blocker and now build all 22 top-level
units; see the [current audit](../../docs/flowce/startup-storage-seams.md).
Compiling `src/ui_gfx.c` in its host mode during the first probe did
produce an ARM object, but `arm-none-eabi-size` reported **5369 bytes of
`.text`, 30 bytes of `.data`, and 78,572 bytes of `.bss`**; `readelf` reported
84 `.text` relocations, including calls to `memcpy`, `malloc`, and `free`.
That object did not meet the early loader's single-section, no-relocation
contract. The newer emulator Archive image links Giac and selected FlowCE UI
code, but its address-fixed code and trial RAM are not a general or physically
validated large-app loader. A full port still needs real Evo keyboard,
storage, lifecycle, and recovery services, full feature integration, and
hardware testing.

Run the current pinned-source compile audit from the repository root:

```powershell
python demo/flowce/probe_upstream_ui.py --all
```

If you want to try the **routine probe** on an OS 7.1.0.4421 calculator,
transfer the generated `.build/flowce/FLOWMIX.py` to RAM and run `FLOWMIX`
from the Python app. The expected result is `NATIVE 15855`, but physical
execution remains unverified. See the [native app install guide](../../docs/building/native-apps.md)
for the experimental loader's precautions.
