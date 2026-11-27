---
title: Phase 7 validation package
sidebar_position: 12
---

# FlowCE Phase 7: hardware validation package

**Status (updated 2026-11-27):** A transfer-ready test kit and a single
[calculator guide](hardware-test-guide.md) cover every current guest-runnable
FlowCE Evo slice on OS 7.1.0.4421. The owner
[reported passes for tests 00, 02, 04, 05, and 06](hardware-results-2026-11-26.md),
including **ON CANCEL** in test 05. The owner also reported passes for the
invalid image, repeated install/removal, and short off/on with **NIGHT**
retained. On 2026-11-27 the owner reported that a longer loading-screen
boot cleared the SmartPad hijack and theme, while `EV2CODE` and `EV2DATA`
remained listed in Archive. Phase 6 reinstalled with `NATIVE 42`, PAPER/empty
editor, then `NATIVE 95` restored usual SmartPad. This is
**not a FlowCE release candidate**: the new nine-case Giac guest diagnostic
is not integrated into the app, while Phase 4 storage and most Phase 5–6
parity are still open.

## Rebuild the kit

From the repository root with the pinned FlowCE source, Arm GNU toolchain,
Python, and MPY v5 compiler:

```powershell
python demo/flowce/prepare_hardware_kit.py
```

The script rebuilds the graph and Phase 2/4/5/6 candidates, copies their
transfer files into numbered folders under `.build/flowce/hardware-kit/`,
includes the guide and hardware results at the kit root, and writes
`MANIFEST.json` with OS version, code hashes, data sizes, and SHA-256 for
every transfer file. It verifies each copied `EV2` file against its source
build manifest. The kit has six isolated folders:

| Folder | Purpose | Expected installer result |
| --- | --- | --- |
| `00-graph` | Earlier FlowCE `mix16` graph demo and its four `EVAPP` carriers | `NATIVE 42`, then `NATIVE 95` on cleanup |
| `02-runtime` | Archived native C++ loader and cleanup | `NATIVE 42`, then `NATIVE 95` |
| `04-services` | Display, FlowCE font face, and key service slice | `NATIVE 42`, then `NATIVE 95` |
| `05-workflow` | Native expression editing and RAM history | `NATIVE 42`, then `NATIVE 95` |
| `06-themes` | Nine source-derived palettes in that workflow | `NATIVE 42`, then `NATIVE 95` |
| `07-invalid-image` | Phase 2 package with a deliberately wrong claimed code digest | `NATIVE 0`; no hook installed |

The invalid package uses the same mutation as
`demo/flowce/validate_phase2.py`: one bit in the claimed code digest is
flipped in every staggered data copy, while the module package stays valid.
Its `EV2DATA.8mp2` SHA-256 matches the rejected emulator specimen from the
Phase 2 validation. The guide requires removing a prior hook before any
module replacement, because all four `EV2` candidates use the same
calculator variable names and the native loader rejects ambiguous data
parts.

## Current evidence and remaining gates

The guest validators establish native execution and the documented screens
for the graph, Phase 2, Phase 4, Phase 5, and Phase 6 candidates. The Phase
2 validator also rejects the deliberately damaged package without changing
SmartPad. Run these commands to repeat those checks against fresh emulated
guests:

```powershell
python demo/flowce/validate_graph_demo.py
python demo/flowce/validate_phase2.py
python demo/flowce/validate_phase4.py
python demo/flowce/validate_phase5.py
python demo/flowce/validate_phase6.py
```

These commands take longer than kit preparation; each creates its own
ignored evidence directory with states, traces, screenshots, and a summary.

## Fresh-boot emulator recovery

To reproduce the emulator's fresh-boot recovery path, run:

```powershell
python demo/flowce/validate_phase7_coldboot.py
```

This first runs the Phase 6 guest validation. It then starts a new emulator
boot from the same flash image **without loading the active NIGHT state**.
The validator checks that SmartPad's original slot is back, both Archive
carriers are still in the guest directory, and a fresh guest USB transfer of
`EV2LOAD.py` can reinstall the archived image. After reinstall, the theme
index is PAPER, expression and history are empty, the native screen draws,
and cleanup restores usual SmartPad. In the recorded run, the code copy
remained at `0x00ffe184`; `phase7-coldboot-summary.json` and all guest
states/traces are in `.build/flowce/phase6-rxaegt2z/`. The
[captured PAPER screen](evidence/phase7-paper-after-coldboot.png) shows the
reinstalled image. The validator discovers the code address in each run,
so that particular address is not a hardware constant.

This is an **emulator cold boot**, not the owner's longer physical off/on.
It demonstrates Archive-carrier retention and guest reinstall in this
emulator model. It also confirms that the chosen theme and editor contents
were not saved by this prototype. The owner confirmed physical retention of
the two Archive carriers and successful Phase 6 reinstall. The
owner's loading-screen boot did clear the physical hook and theme.

The [calculator guide](hardware-test-guide.md) is the physical acceptance
procedure. Record its results before changing compatibility claims. A short
standby test and a later loading-screen boot are separate observations:
Archive-carrier retention, hook retention, and mutable session persistence
are different properties. The current images save no session.

The remaining Phase 7 release gates include the actual Giac-backed FlowCE
workflow, all standard features against the pinned CE reference, a safe
on-device storage API, memory and cancellation stress, long-boot recovery,
and a tested large-image reinstall after the longer-boot hardware check. None is implied
by a successful theme or graph demo.
