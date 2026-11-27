---
title: Phase 0 baseline
sidebar_position: 1
---

# FlowCE Phase 0: pinned reference and repeatable baseline

**Status (2026-11-26):** Phase 0 host and Evo emulator baseline captured.
The owner [reported `00 pass` on hardware](hardware-results-2026-11-26.md)
for the `FLOWDEMO` checklist. This is a reference for a future port, not a
claim that full FlowCE runs on the Evo.

## Pinned inputs

| Item | Pin / observation |
| --- | --- |
| Standard upstream release | [FlowCE v2.4](https://github.com/tommyb3ll/FlowCE/releases/tag/v2.4), source tag `e84a621858cbcefb2637d165f119f9157f02df24` |
| Giac submodule in that tag | `054c86b4c7bd6b91993e096a57b17b389b50fcb5` |
| Published package | [FlowCE.b84](https://github.com/tommyb3ll/FlowCE/releases/download/v2.4/FlowCE.b84), 1,189,847 bytes; SHA-256 `e52d0e773cb869efedfc7d1993a2a00a4e02875756743aa122f1821b59ab6f7d` |
| Container | 47 ZIP entries, including 43 `AppIns*.8xv` entries totaling 2,801,838 uncompressed bytes; `METADATA` says `bundle_target_device:84CE` |
| Evo target | Supplied OS bundle `TI84Evo_Bundle_7.1.0.4421.84b2`; `FLOWDEMO.py` SHA-256 `5e335cb36aef9e00d4d744f92c59f48dc0dc7dd251b3156f3cdb534d5c0f9afb` |
| Local tools | Arm GNU 14.2.1 (20241119), Python 3.14.7, Cargo/Rust 1.98.1, Ubuntu g++ 15.2.0, `mpy-cross` 1.12 / MPY v5 |

The previously inspected site download was a repacked ZIP of 1,193,507 bytes
with SHA-256 `29742c781b3a4b0add5fb1bd575c2cecd33a1f7d12aadf3aae907eba30557d20`.
Its 47 named member contents match the release asset byte for byte; the ZIP
wrapper differs. Use the release asset hash above for the frozen reference.
`FLOWDEMO` itself remains pinned to earlier upstream main commit
`68cddf63227fac3e17b571a43ff8aa2b22cc1839`; its `mix16` routine is a
narrow graphics probe, not a build of the v2.4 release.

The v2.4 [makefile](https://github.com/tommyb3ll/FlowCE/blob/e84a621858cbcefb2637d165f119f9157f02df24/makefile)
defaults to `APPLANG=en VARIANT=normal UNITS=0 STEPS=0 TILOOK=0 KHICAS=0`.
Its comments identify the published `FlowCE.b84` as the **steps-enabled**
build, and the checked-in CE build wrapper has an `en-steps-v15` target using
`APPLANG=en STEPS=1`. Thus the source's default is not the product baseline.
The `.b84` metadata contains no full compiler invocation or source commit;
the exact build flags of the downloaded binary are **not independently
attested by the package**. Treat `APPLANG=en STEPS=1 VARIANT=normal UNITS=0
TILOOK=0 KHICAS=0` as the source-documented target profile, with that
provenance limit. The local Arm toolchain is for the Evo demo, not the CE
release; the upstream CE build uses CEdev v15 tooling.

## Reference measurements

The pinned source's `tests/host/run_tiinput_tests.sh` passed **266 cases**
and its 20,000-line random property run. `run_mathedit_tests.sh` passed
**227 cases** and **200,000 fuzz steps**. With Ubuntu g++ 15, the unmodified
`run_mathinput_tests.sh` does not compile because its `-Werror` treats
missing-field-initializer warnings as errors. Adding
`-Wno-missing-field-initializers` allowed the test to run, but **one of 32
cases failed, with two of 800 checks failing** in `operators and spacing`:
`dot.y/dot.h` at test line 417 and operator x-position at line 421. The
other 31 cases, including random buffers and corpus, passed. This is a
reference-side failure on this host, not an Evo regression; Phase 0 records
it rather than changing upstream tests.

The pinned Giac submodule built as a Linux host executable with upstream
`tools/hostgiac/build.sh phase0`. Exact host outputs are in
[the comparison corpus](../../demo/flowce/phase0_math.tsv). One step output for
`diff(x^3,x)` was `Power rule: diff(x^3, x)=(3*x^2)` followed by
`FlowCE answer: 3*x^2`. These are **upstream host driver** observations,
not CE app screenshots or confirmation that the published release renders
them identically.

The [parity matrix](parity-matrix.md) records the available host reference,
Evo demo observations, and missing CE/Evo full-app observations per feature.
It is the comparison target for later phases.

## Evo graph baseline

`python demo/flowce/validate_graph_demo.py` passed again on 2026-11-26.
It rebuilt the 1,561-byte native event callback, sent four `EVAPP` modules
and `FLOWDEMO.py` via guest USB, installed from Python (`NATIVE 42`), entered
the SmartPad tile, and traced the native callback at `0x200ab000` and the
ported `mix16` routine. Down changed the curve selector; Enter changed the
trace cursor; all three screen hashes differed. Leaving and rerunning the
installer returned `NATIVE 95` and restored callback `0x00674390`. Every
guest run reported zero resets. Raw evidence from this pass is under ignored
`.build/flowce/graph-lwhgmdyk/` (screens, states, and trace text). The
[tracked evidence](../../demo/flowce/evidence/native-graph-report.md) explains the same
validator's trace assertions and shows representative screens.

This validates one original FlowCE blend function plus **new** Evo graph/UI
glue. It does not execute the CE package, its Giac CAS, or its actual graph
engine. The traced RAM addresses and RGB565 adapter are emulator observations
for the supplied OS. The owner subsequently reported the graph checklist
passing on hardware; no on-device instruction trace or pixel dump was supplied.

## Reproduce

From this repository root in PowerShell, with Git, Python, Arm GNU, Rust,
WSL Ubuntu/g++, and sibling `../ti84evo-emu` installed:

```powershell
if (!(Test-Path .build/FlowCE/.git)) { git clone https://github.com/tommyb3ll/FlowCE.git .build/FlowCE }
git -C .build/FlowCE fetch --tags origin v2.4
$release = Join-Path (Get-Location).Path '.build/flowce/release-src'
if (!(Test-Path $release)) { git -C .build/FlowCE worktree add --detach $release v2.4 }
git -C .build/flowce/release-src submodule update --init src/giac
Invoke-WebRequest 'https://github.com/tommyb3ll/FlowCE/releases/download/v2.4/FlowCE.b84' -OutFile .build/flowce/FlowCE-v2.4-release.b84
(Get-FileHash .build/flowce/FlowCE-v2.4-release.b84 -Algorithm SHA256).Hash
```

The `worktree add` path is relative to the existing `.build/FlowCE` checkout;
if it is already present, skip that line. Verify both source SHAs with
`git -C .build/flowce/release-src rev-parse HEAD` and the same command for
`src/giac`.

```powershell
$src = '/mnt/c/Users/conner/Documents/Projects/evo-jailbreak/.build/flowce/release-src'
wsl -d Ubuntu -- bash -lc "cd $src && bash tests/host/run_tiinput_tests.sh"
wsl -d Ubuntu -- bash -lc "cd $src && bash tests/host/run_mathedit_tests.sh"
wsl -d Ubuntu -- bash -lc "cd $src && CXX='g++ -Wno-missing-field-initializers' bash tests/host/run_mathinput_tests.sh"
wsl -d Ubuntu -- bash -lc "cd $src && HG_BUILD=/home/conner/flowce-phase0-host JOBS=4 bash tools/hostgiac/build.sh phase0"
wsl -d Ubuntu -- bash -lc "ASAN_OPTIONS=detect_leaks=0 /home/conner/flowce-phase0-host/bin/hostgiac-phase0 -p -e 'factor(x^2-1)'"
python demo/flowce/validate_graph_demo.py
```

Adjust the WSL path and Linux home directory to your own checkout. The
`mathinput` command is **expected to report one failed case** on the tested
g++ 15.2.0 environment. The graph validator creates a fresh evidence folder
and prints its location.

## Optional physical check

On OS 7.1.0.4421, follow [the graph demo install sequence](../../demo/flowce/README.md): run
`FLOWDEMO` for `NATIVE 42`, open SmartPad and check the parabola and
Up/Down/Enter controls, leave normally, then run `FLOWDEMO` again for
`NATIVE 95`. Record the exact results and whether the normal SmartPad tile
works afterward. A long-off/loading-screen restart observation is useful
but can be done later. **Hardware result: owner-reported pass for test 00;**
see the [results record](hardware-results-2026-11-26.md). Long-off behavior
remains untested.
