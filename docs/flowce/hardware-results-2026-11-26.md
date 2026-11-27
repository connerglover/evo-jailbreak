---
title: Calculator results, November 26
sidebar_position: 13
---

# TI-84 Evo hardware results — 2026-11-26

The calculator owner reported the following results after following the
[hardware test guide](hardware-test-guide.md) on the TI-84 Evo previously
identified as running OS **7.1.0.4421**:

```text
00 pass
02 pass
04 pass
05 pass "ON CANCEL"
06 pass
07 pass
repeat install/removal: pass
short off/on: pass; same theme (NIGHT)
long off/loading-screen boot: pending
```

| Test | Owner-reported result | What the checklist exercised |
| --- | --- | --- |
| 00 Graph | Pass | `FLOWDEMO` install, graph screen and controls, quit, cleanup, usual SmartPad return. |
| 02 Runtime | Pass | `EV2LOAD` install and removal, SmartPad entry and normal return. |
| 04 Services | Pass | Native display, FlowCE font/π, Up/Down/Enter interaction, cleanup. |
| 05 Workflow | Pass; **ON CANCEL** explicitly seen | `X^2-1` entry, edit/history route, ON handling, cleanup. |
| 06 Themes | Pass | Nine named theme changes with expression retained, cleanup. |
| 07 Invalid image | Pass | The deliberately damaged image was rejected and SmartPad stayed normal, as specified by the guide. |
| Repeat install/removal | Pass | The Phase 6 image was installed and removed twice, with normal SmartPad after each removal. |
| Short off/on | Pass; **NIGHT** remained | The Phase 6 hook and selected NIGHT theme were still visible after a brief off/on. |

The word **pass** is the owner's result against the guide, which specified
`NATIVE 42` on installation and `NATIVE 95` on removal for these five tests.
Those individual numbers, photos, and timing were not separately supplied
in this report. For the three extra results, the owner's two following
"pass" replies are interpreted in the [guide's order](hardware-test-guide.md):
repeat install/removal, then short off/on. The earlier emulator evidence
contains instruction traces;
this hardware report is direct user observation of the screens and behavior,
not an on-device instruction trace or a memory dump.

This establishes an encouraging physical result for the **specific small
native images** in the kit. It does not show that the roughly 1.16 MiB ARM
Giac link probe runs in the guest, that FlowCE's full UI or graph engine has
been ported, that user data persists, or that the OS-owned candidate memory
is safe under every operation. The stated OS version came from the owner's
earlier About report; it was not repeated alongside this test message.

## Check still awaiting a physical result

- Longer off period ending in a loading-screen boot: observe hook state and
  whether `EV2CODE`/`EV2DATA` remain in Archive **before** rerunning the
  installer.

The exact steps and the order for removing a hook before replacing its
archive modules are in the [guide](hardware-test-guide.md). These deferred
check is separate from the reported passes. The short off/on result shows
retained in-memory hook/theme state during that standby interval; it does
not demonstrate a saved theme or session across a loading-screen boot.
There is no transferable Phase 1 physical package. The Phase 3 Giac guest
diagnostic now runs in the emulator but has no hardware-safe memory layout
or physical test package.
