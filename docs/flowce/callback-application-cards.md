---
title: Calculus application cards in the callback build
sidebar_position: 39
---

# Calculus application cards in the callback build

The full FlowEVO SmartPad callback image opens all six original FlowCE v2.4
**F2 Calculus → Applications** cards with Evo keys. Each card was run from a
separate emulator guest state with the tested Archive image installed. The
exact results match the pinned FlowCE host calls used by the earlier
[direct-input trial](xip-application-cards.md). This has not run on physical
hardware.

| Card | Input from original form | Exact result | Decimal form |
| --- | --- | --- | --- |
| Area | `area(x,0,1)` | `1/2` | `0.5` |
| Disks / washers | `volume(x,0,1,y=0)` | `pi/3` | `1.0472` |
| Shells | `volume(x,0,1,x=0)` | `2*pi/3` | `2.0944` |
| Arc length | `arclength(x,0,1)` | `sqrt(2)` | `1.41421` |
| Surface area | `surfacearea(x,0,1,y=0)` | `pi*sqrt(2)` | `4.44288` |
| Average value | `average(x^(2),0,3)` | `3` | Not checked |

![Area answer in the callback build](evidence/flowevo-callback-application-area.png)

![Shells answer in the callback build](evidence/flowevo-callback-application-shells.png)

The [replay](../../demo/flowce/validate_callback_application_cards.py)
checks the native result history, first form field, decimal form where
applicable, and a trace through original native `Console_NewLine` for Area.
Each case saves its answer on normal Quit, releases the OS allocation,
restores the SmartPad slot, leaves the archived code unchanged, makes no new
placeholder service call, and reports zero guest resets. The
[result record](../../demo/flowce/evidence/flowevo-callback-application-cards.json)
pins the tested image hash and six result-screen hashes. The
[hardware kit packager](../../demo/flowce/package_callback_trial.py) now
requires this six-case record before emitting a manifest.

## Worked steps

From the six checked result states, the
[step replay](../../demo/flowce/validate_callback_application_steps.py)
pressed Enter to open each original worked-step viewer. It traversed **34
pages**: Area 4, Disks 6, Shells 6, Arc length 5, Surface area 7, and
Average value 6. Each page had distinct content. The first and final page
of every card, and all four Area pages, matched the earlier direct-input
reference after cropping the changing status bar. The Area path also traced
original native `focus_steps()` at `0x00e4c190` in the tested image.

![Area power-rule step](evidence/flowevo-callback-application-area-step-2.png)

![Disks final step](evidence/flowevo-callback-application-discs-step-6.png)

Each viewer returned to its answer, saved that answer on Quit, released the
OS allocation, restored the SmartPad slot, left the Archive image intact,
and reported zero guest resets. The
[34-page record](../../demo/flowce/evidence/flowevo-callback-application-steps.json)
contains each screen and content hash. The packager requires the matching
record for the image it ships. The five non-Area viewers' intervening pages
were traversed and checked for distinct content, but do not yet have
independent direct-input references.

## Reproduce

Build the [owned callback image](owned-callback-fiber-trial.md) and keep the
printed run directory. From the repository root:

```powershell
$run='.build/flowce/giac-guest-<printed-run-id>'
python demo/flowce/validate_callback_application_cards.py $run
python demo/flowce/validate_callback_application_steps.py $run
python demo/flowce/package_callback_trial.py $run
```

These are one simple function and bound set per card. Other bounds, invalid
form input, the five non-Area cards' intervening step content, exact CE
screen appearance, and physical calculator behavior remain unverified. The earlier direct-mode
full image cleared RAM on the first key on hardware; this callback image has
not yet had that physical first-key test.
