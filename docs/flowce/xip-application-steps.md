---
title: Calculus worked steps
sidebar_position: 61
---

# Calculus worked steps

The original FlowCE application answers offer **steps enter**. From the
[six checked application cards](xip-application-cards.md), the Evo guest
presses Enter on each answer and reaches its native worked-step view. It
moves Right through every numbered page, reviews each first and final
screen, then presses Enter to return to the answer. The first screen shows
the applicable rule in every case:

| Card | First reviewed step | Pages traversed | Final screen |
| --- | --- | ---: | --- |
| [Area](evidence/flowevo-application-steps-area-1.png) | Area between curves | 4 | [Answer `1/2`](evidence/flowevo-application-steps-area-4.png) |
| [Disks / washers](evidence/flowevo-application-steps-volume-discs.png) | Disk method | 6 | [Answer `pi/3`](evidence/flowevo-application-steps-volume-discs-final.png) |
| [Shells](evidence/flowevo-application-steps-volume-shells.png) | Shell method | 6 | [Answer `2*pi/3`](evidence/flowevo-application-steps-volume-shells-final.png) |
| [Arc length](evidence/flowevo-application-steps-arclength.png) | Arc length | 5 | [Answer `sqrt(2)`](evidence/flowevo-application-steps-arclength-final.png) |
| [Surface area](evidence/flowevo-application-steps-surfacearea.png) | Surface area | 7 | [Answer `pi*sqrt(2)`](evidence/flowevo-application-steps-surfacearea-final.png) |
| [Average value](evidence/flowevo-application-steps-average.png) | Average value | 6 | [Answer `3`](evidence/flowevo-application-steps-average-final.png) |

The Area case also checks the two middle page images. Its second page shows
the power rule and the third evaluates the bounds. The other five cases
check the first and final page images and traverse the intervening pages
without pinning their content. The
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

The screens are Evo guest outputs, not captured TI-84 Plus CE references;
the five cards' intermediate page content, exact CE visual parity, and
physical Evo execution remain unproven. The physical
full image still has an unresolved first-key RAM clear after its splash.
