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
long off/loading-screen boot: SmartPad hijack and theme gone; EV2CODE and EV2DATA retained in Archive (reported 2026-11-27)
post-boot reinstall: NATIVE 42, PAPER/empty editor, NATIVE 95, usual SmartPad (reported 2026-11-27)
32 KiB OS arena probe: NATIVE 42, usual SmartPad, NATIVE 91, usual SmartPad (reported 2026-11-27)
96,624-byte OS arena probe: NATIVE 42, usual SmartPad, NATIVE 91, usual SmartPad (reported 2026-11-27)
306,196-byte OS arena probe: NATIVE 42, usual SmartPad, NATIVE 91, usual SmartPad (reported 2026-11-27)
330,888-byte OS arena probe: NATIVE 42, usual SmartPad, NATIVE 91, usual SmartPad (reported 2026-11-27)
330,980-byte OS arena probe: NATIVE 42, usual SmartPad, NATIVE 91, usual SmartPad (reported 2026-11-27)
431,044-byte OS arena probe: NATIVE 42, usual SmartPad, NATIVE 91, usual SmartPad (reported 2026-11-27)
initial full-image transfer report corrected: module had not been installed (2026-11-28)
WebTILP full-image transfer: no warning; XIPALN NATIVE 40; usual SmartPad (reported 2026-11-28)
FLOWRUN full-image launch: NATIVE 42, FlowEVO splash, first key 5 then RAM Cleared (reported 2026-11-28)
SKIPRUN splash-exit isolation: NATIVE 42, FlowEVO splash, first key 5 then RAM Cleared; normal Home returned (reported 2026-11-28)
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
| Long off/loading-screen boot | SmartPad hijack and theme gone; `EV2CODE` and `EV2DATA` retained | The owner saw the loading screen after a full power-off, found no SmartPad hijack or retained theme, and then confirmed both carriers were still listed in Archive in TI Connect Evo. |
| Post-boot reinstall | Pass | With the retained Phase 6 carriers, `EV2LOAD` showed `NATIVE 42`; SmartPad reopened with PAPER and an empty editor; after quitting, a second `EV2LOAD` showed `NATIVE 95` and restored usual SmartPad. |
| 32 KiB OS arena probe | Pass | The new [guest-facing callback kit](hardware-owned-arena-probe.md) showed `NATIVE 42`, usual SmartPad, `NATIVE 91`, and usual SmartPad. The callback checks allocate, one-word read/write, release, and allocator-slot clear; the owner reported screens, not a memory trace. |
| 96,624-byte OS arena probe | Pass | The [bounded kit](hardware-owned-arena-96k-probe.md) showed `NATIVE 42`, usual SmartPad, `NATIVE 91`, and usual SmartPad. |
| 306,196-byte OS arena probe | Pass | The [bounded kit](hardware-owned-arena-306k-probe.md) showed `NATIVE 42`, usual SmartPad, `NATIVE 91`, and usual SmartPad. It checked first, middle, and last words, released the block, and restored SmartPad. |
| 330,888-byte OS arena probe | Pass | The [bounded kit](hardware-owned-arena-330k-probe.md) showed `NATIVE 42`, usual SmartPad, `NATIVE 91`, and usual SmartPad. It checks the first, middle, and last words and releases the block. This is a screen report, not an on-device memory trace. |
| 330,980-byte OS arena probe | Pass | The [exact-size bounded kit](hardware-owned-arena-331k-probe.md) showed `NATIVE 42`, usual SmartPad, `NATIVE 91`, and usual SmartPad. Its source checks first, middle, and last words and releases the block; the physical evidence is the owner's screen sequence. |
| 431,044-byte OS arena probe | Pass | The [larger bounded kit](hardware-owned-arena-431k-probe.md) showed `NATIVE 42`, usual SmartPad, `NATIVE 91`, and usual SmartPad. Its source checks first, middle, and last words and releases the block; the physical evidence is the owner's screen sequence. |
| Full-image transfer, corrected | TI Connect Evo rejected the 2 MB module; WebTILP transferred it without a warning; `XIPALN` showed `NATIVE 40`, then usual SmartPad | The [read-only alignment checker](hardware-xip-alignment-probe.md) scans and hashes the full 2,025,244-byte image, rejects duplicates, and reports address modulo 4. The owner clarified that the earlier `XIPCHK` success report did not involve an installed module. No full-image execution was attempted. |
| Full-image launch | `FLOWRUN` showed `NATIVE 42`; SmartPad showed FlowEVO splash; pressing 5 led to a black screen, TI startup, and `RAM Cleared` | The [physical launch trial](hardware-full-image-launch-trial.md) reached native splash rendering but failed before the editor. An earlier cos press was recalled with the same reset. SmartPad opened normally after reset; PRGM showed no Python programs, while `GIACTXT MPY` remained listed in Mem Management/Delete. |
| Splash-exit isolation | `SKIPRUN` showed `NATIVE 42`; SmartPad showed FlowEVO splash; pressing 5 again cleared RAM, then normal Home returned | The [controlled variant](hardware-splash-exit-isolation.md) bypasses one native splash-exit call. The repeated failure means that call alone does not explain the reset; no editor behavior was demonstrated on hardware. |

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

The later bounded OS arena probes strengthen the physical evidence for the
firmware allocator path, up to the 431,044-byte requirement of the 200 KB-heap
FlowEVO image in one short callback. They do not resolve long-session RAM
stability, pressure, relocation, or the behavior of the full image. Their procedures
and emulator traces are linked in the table above.

## Longer loading-screen boot result

On 2026-11-27, the owner reported that a full power-off leading to a
loading screen **removed the SmartPad hijack and its selected theme**. This
is direct physical observation, not a trace. It contradicts persistence of
the in-RAM callback and theme state across that boot path. A future release
needs a reinstallation or recovery path after such a boot. The owner did not
initially check the carrier modules. In a follow-up check before replacing
them, the owner confirmed **both `EV2CODE` and `EV2DATA` remained listed in
Archive** in TI Connect Evo. The owner then ran the Phase 6 `EV2LOAD`
installer: **`NATIVE 42`**, SmartPad with **PAPER** and an **empty editor**,
**`NATIVE 95`** on cleanup, and usual SmartPad again. This is physical
evidence of carrier retention and reinstall through this boot path. It does
not prove mutable session persistence, since the theme and editor contents
reset, or establish the same behavior for the large FlowEVO image.

The exact steps and the order for removing a hook before replacing its
archive modules are in the [guide](hardware-test-guide.md). The short off/on
result shows retained in-memory hook/theme state during that standby
interval; it does not demonstrate a saved theme or session across a
loading-screen boot.
The full native image now has an owner-reported physical WebTILP transfer and
readback result through the separate `XIPALN` checker. The first physical
launch reached FlowEVO's splash, then the first key caused `RAM Cleared`.
The combined Giac guest diagnostic works in the emulator, but its editor,
Archive adapters, normal Quit, and long-session behavior have not been
demonstrated on hardware.

## Callback allocation lifetime result — 2026-11-28

The owner reported `42 and then 95` from the
[CALLIFE kit](hardware-callback-lifetime-probe.md). In this kit the second
number is conditional on a later SmartPad callback verifying the retained
32 KiB OS allocation and releasing it. The owner did not separately report
the SmartPad screens or provide a memory trace. This is bounded evidence
for that two-callback allocation path, not for the full FlowEVO image or
its first-key behavior on hardware.
