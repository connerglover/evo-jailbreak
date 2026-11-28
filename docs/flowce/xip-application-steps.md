---
title: Calculus worked steps
sidebar_position: 61
---

# Calculus worked steps

The original FlowCE application answers offer **steps enter**. From the
[six checked application cards](xip-application-cards.md), the Evo guest
presses Enter on each answer and reaches its native worked-step view.
The first screen shows the applicable rule in every case:

| Card | First reviewed step | Screen count shown |
| --- | --- | ---: |
| [Area](evidence/flowevo-application-steps-area-1.png) | Area between curves | 4 |
| [Disks / washers](evidence/flowevo-application-steps-volume-discs.png) | Disk method | 6 |
| [Shells](evidence/flowevo-application-steps-volume-shells.png) | Shell method | 6 |
| [Arc length](evidence/flowevo-application-steps-arclength.png) | Arc length | 5 |
| [Surface area](evidence/flowevo-application-steps-surfacearea.png) | Surface area | 7 |
| [Average value](evidence/flowevo-application-steps-average.png) | Average value | 6 |

The Area case also moves Right through all four pages. Its second page shows
the power rule, the third evaluates the bounds, and the final page displays
`1/2`. Enter returns to the exact Area answer. The
[guest trace](../../demo/flowce/evidence/flowevo-application-steps-native-trace.log)
enters relocated native `focus_steps()` from the Area result. The
[validator](../../demo/flowce/validate_xip_application_steps.py) checks the
reviewed screen hashes, unchanged Archive image, no new placeholder-service
calls, zero guest resets, and normal Quit with the OS allocation released
and usual SmartPad restored. Its
[record](../../demo/flowce/evidence/flowevo-application-steps.json) holds
the hashes and image identity.

## Reproduce

Build the OS-owned XIP image with the
[OS matrix trial flags](xip-native-os-matrix-trial.md#reproduce). Run the
application form and card validators first to create matching result states:

```powershell
$run='.build/flowce/giac-guest-<run-id>'
python demo/flowce/validate_xip_application_form.py $run
python demo/flowce/validate_xip_application_cards.py $run
python demo/flowce/validate_xip_application_steps.py $run
```

The other five cards have only their first worked-step page checked. The
screens are Evo guest outputs, not captured TI-84 Plus CE references; exact
CE visual parity and physical Evo execution remain unproven. The physical
full image still has an unresolved first-key RAM clear after its splash.
