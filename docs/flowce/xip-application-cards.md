---
title: Calculus application cards
sidebar_position: 60
---

# Calculus application cards

The pinned standard FlowCE v2.4 has six cards under **F2 Calculus →
Applications**. The [Area form replay](xip-application-form-key.md) covers the
first card. A second guest replay now opens the other five cards with Evo
keys, fills their original fields, evaluates with native Giac, and compares
the answers with the pinned host driver.

![Original application card menu](evidence/flowevo-application-cards-menu.png)

| Card | Form call in guest history | Exact result | Decimal form |
| --- | --- | --- | --- |
| [Disks / washers](evidence/flowevo-application-volume-discs.png) | `volume(x,0,1,y=0)` | `pi/3` | `1.0472` |
| [Shells](evidence/flowevo-application-volume-shells.png) | `volume(x,0,1,x=0)` | `2*pi/3` | `2.0944` |
| [Arc length](evidence/flowevo-application-arclength.png) | `arclength(x,0,1)` | `sqrt(2)` | `1.41421` |
| [Surface area](evidence/flowevo-application-surfacearea.png) | `surfacearea(x,0,1,y=0)` | `pi*sqrt(2)` | `4.44288` |
| [Average value](evidence/flowevo-application-average.png) | `average(x^(2),0,3)` | `3` | not separately checked |

All five exact results and the four decimal forms matched the pinned host
driver for the same mathematical calls. The editor serializes the square
key as `x^(2)`; the host comparison used the equivalent `x^2`. The
[validator](../../demo/flowce/validate_xip_application_cards.py) checks
the first native form field begins with lowercase `x`, the console text,
the Archive image bytes, no new placeholder service calls, and zero guest
resets. After the final card, normal Quit releases the category 0 OS
allocation and usual SmartPad reopens. The
[record](../../demo/flowce/evidence/flowevo-application-cards.json)
contains all five screen hashes and the checked image SHA-256
`a865bcc56d9e6b6d955708f2da7a6a09c284c83bbde9cda8d08c477740aa2871`.

## Reproduce

Build the OS-owned XIP image with the
[OS matrix trial flags](xip-native-os-matrix-trial.md#reproduce), then run:

```powershell
python demo/flowce/validate_xip_application_form.py `
  .build/flowce/giac-guest-<run-id>
python demo/flowce/validate_xip_application_cards.py `
  .build/flowce/giac-guest-<run-id>
```

These are one set of simple functions and bounds per card, run in the
emulator. The [worked-step replay](xip-application-steps.md) checks the
first and final pages of every card, traverses every page, and checks all
four Area pages. Other inputs, error paths, the intervening step-page
content of the other five cards, comparison with CE screens, and execution of
the full image on the physical Evo remain open.
The earlier full image reached the owner's calculator splash, but its first
key caused **RAM Cleared**.
