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

## Edited upper bounds

A second [replay](../../demo/flowce/validate_callback_application_bounds.py)
enters each form, types its original upper bound (`1`, or `3` for Average),
presses Del, and replaces it with `2`. It reads the original form's `AF_B`
field before and after the edit. The resulting calls and answers match the
pinned FlowCE v2.4 host build, SHA-256
`9f4a0035e06a1b57a33105a6fb1ee83f9af5aa7c9cd44b9ba840748ffcdbc660`.

| Card | Edited call | Exact result | Decimal form |
| --- | --- | --- | --- |
| Area | `area(x,0,2)` | `2` | Not checked |
| Disks / washers | `volume(x,0,2,y=0)` | `8*pi/3` | `8.37758` |
| Shells | `volume(x,0,2,x=0)` | `16*pi/3` | `16.7552` |
| Arc length | `arclength(x,0,2)` | `2*sqrt(2)` | `2.82843` |
| Surface area | `surfacearea(x,0,2,y=0)` | `4*pi*sqrt(2)` | `17.7715` |
| Average value | `average(x^(2),0,2)` | `4/3` | `1.33333` |

![Area upper bound edited to two](evidence/flowevo-callback-application-area-edited.png)

![Average value after editing](evidence/flowevo-callback-application-average-two.png)

The [checked record](../../demo/flowce/evidence/flowevo-callback-application-bounds.json)
contains the before/after field values, result screen hashes, saved answers,
unchanged Archive image, stable placeholder-service count, normal Quit, and
zero guest resets. These are emulator results on one alternate bound set.

## Missing-bound errors and recovery

The [error replay](../../demo/flowce/validate_callback_application_errors.py)
leaves the upper bound empty after entering the lower bound, then presses
Enter to compute. Area and both Volume cards show **“this one too, or
neither”** because their bounds are optional as a pair. Arc length, Surface
area, and Average value show **“fill this in first”** because their bounds
are required. The replay reads the native error text and selected field
from guest memory and confirms that no history row was added.

![Area requires both bounds together](evidence/flowevo-callback-application-area-error.png)

![Arc length requires its upper bound](evidence/flowevo-callback-application-arclength-error.png)

After the error, typing `2` in the selected upper field produces the same
host-matching answer shown in the edited-bound table. All six recovery
paths saved their result on Quit, restored the SmartPad slot, left the
Archive image intact, made no new placeholder-service calls, and reported
zero guest resets. The
[six-case record](../../demo/flowce/evidence/flowevo-callback-application-errors.json)
pins the error messages, selected fields, screen hashes, and recovered
answers. This checks one missing-field error per card; other invalid input
classes and boundary values remain open.

## Reproduce

Build the [owned callback image](owned-callback-fiber-trial.md) and keep the
printed run directory. From the repository root:

```powershell
$run='.build/flowce/giac-guest-<printed-run-id>'
python demo/flowce/validate_callback_application_cards.py $run
python demo/flowce/validate_callback_application_steps.py $run
python demo/flowce/validate_callback_application_bounds.py $run
python demo/flowce/validate_callback_application_errors.py $run
python demo/flowce/package_callback_trial.py $run
```

The host reference can be reproduced with the pinned Phase 0 build:

```powershell
wsl -d Ubuntu -- bash -lc 'ASAN_OPTIONS=detect_leaks=0 /home/conner/flowce-phase0-host/bin/hostgiac-phase0 -p -k -F -e "area(x,0,2)" -e "volume(x,0,2,y=0)" -e "volume(x,0,2,x=0)" -e "arclength(x,0,2)" -e "surfacearea(x,0,2,y=0)" -e "average(x^2,0,2)"'
```

These are two simple bound sets per card. Broader bounds, other invalid
form inputs, the five non-Area cards' intervening step content, exact CE
screen appearance, and physical calculator behavior remain unverified. The earlier direct-mode
full image cleared RAM on the first key on hardware; this callback image has
not yet had that physical first-key test.
