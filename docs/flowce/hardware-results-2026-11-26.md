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
```

| Test | Owner-reported result | What the checklist exercised |
| --- | --- | --- |
| 00 Graph | Pass | `FLOWDEMO` install, graph screen and controls, quit, cleanup, usual SmartPad return. |
| 02 Runtime | Pass | `EV2LOAD` install and removal, SmartPad entry and normal return. |
| 04 Services | Pass | Native display, FlowCE font/π, Up/Down/Enter interaction, cleanup. |
| 05 Workflow | Pass; **ON CANCEL** explicitly seen | `X^2-1` entry, edit/history route, ON handling, cleanup. |
| 06 Themes | Pass | Nine named theme changes with expression retained, cleanup. |

The word **pass** is the owner's result against the guide, which specified
`NATIVE 42` on installation and `NATIVE 95` on removal for these five tests.
Those individual numbers, photos, and timing were not separately supplied
in this report. The earlier emulator evidence contains instruction traces;
this hardware report is direct user observation of the screens and behavior,
not an on-device instruction trace or a memory dump.

This establishes an encouraging physical result for the **specific small
native images** in the kit. It does not show that the roughly 1.16 MiB ARM
Giac link probe runs in the guest, that FlowCE's full UI or graph engine has
been ported, that user data persists, or that the OS-owned candidate memory
is safe under every operation. The stated OS version came from the owner's
earlier About report; it was not repeated alongside this test message.

## Checks still awaiting a physical result

- `07-invalid-image`: loader rejection should show `NATIVE 0` and leave
  SmartPad normal.
- Repeat install/removal of the Phase 6 image: check that the normal tile
  returns after each cycle.
- Short off/on with a Phase 6 hook active: observe hook and chosen theme.
- Longer off period ending in a loading-screen boot: observe hook state and
  whether `EV2CODE`/`EV2DATA` remain in Archive **before** rerunning the
  installer.

The exact steps and the order for removing a hook before replacing its
archive modules are in the [guide](hardware-test-guide.md). These deferred
checks are separate from the five reported passes. There is no transferable
Phase 1 physical package and no guest-running Phase 3 Giac image to test.
