---
title: Evo angle mode adapter
sidebar_position: 45
---

# Evo angle mode adapter

The pinned FlowCE v2.4 startup reads the CE OS's degree/radian flag and
passes a Boolean to Giac. The Evo OS 7.1.0.4421 Mode page offers **Radian,
Degree, and Gradian**. The Evo overlay now reads three observed OS selection
bytes, initializes Giac with its matching mode 0, 1, or 2, and labels the
original FlowCE status bar `RAD`, `DEG`, or `GRD`.

This is an **OS-version-specific emulator adapter**. It is not a verified
public Evo API or a physical calculator result.

## Evidence for the mapping

The guest Calculator Mode page visibly selected each mode. In emulator RAM,
the low bytes at `0x200a89f8`, `0x200a8a04`, and `0x200a8a10` formed
Radian, Degree, and Gradian indicators respectively. The untouched Home
state had all three clear and the OS Mode page showed Radian. Changing to
Degree produced `(0,1,0)` at Home; changing to Gradian produced `(0,0,1)`.
Those indicator bytes remained in the guest state while FlowEVO ran.

The supplied OS flash has pointers to those addresses at mapped offsets
`0x0054f8a8`, `0x0054ebd0`, and `0x0054f3ec` respectively. The pointer
hits support that the firmware refers to the addresses; their **angle
meaning comes from the controlled guest Mode-page changes and outputs**, not
from a symbol name. The validator checks those pointer words in the supplied
flash image on every replay. Physical RAM layout and persistence across a loading
screen remain unverified.

## Reproduce

Build the [OS-owned XIP image](xip-archive-named-trial.md#reproduce), then run:

```powershell
python demo/flowce/validate_pic_owned_data.py .build/flowce/giac-guest-<run-id>
python demo/flowce/validate_xip_angle_mode.py .build/flowce/giac-guest-<run-id>
```

The validator starts with the same guest Home state for all three cases.
For Degree and Gradian it enters the OS Calculator's Mode page, selects the
mode, returns Home, then opens FlowEVO through SmartPad. It enters
`sin(1.)` through the physical-key script. Native Giac returns:

| OS mode | Native result | Independent `sin` reference |
| --- | ---: | ---: |
| Radian | `0.841471` | `sin(1)` = `0.8414709848` |
| Degree | `0.0174524` | `sin(π/180)` = `0.0174524064` |
| Gradian | `0.0157073` | `sin(π/200)` = `0.0157073173` |

The validator reads each result from the **original FlowCE console history**
in guest RAM, checks it against the independent host value, verifies the
three OS indicator bytes, requires zero guest resets, and checks that the
XIP executable remains unchanged. The [machine-readable result](../../demo/flowce/evidence/flowevo-angle-mode.json)
records the numbers and indicator states. The original UI rendered the
matching labels and answers:

![Radian result](evidence/flowevo-angle-radian.png)

![Degree result](evidence/flowevo-angle-degree.png)

![Gradian result](evidence/flowevo-angle-gradian.png)

The tested image was **2,024,608 bytes** and requested **331,012 bytes** of
OS-owned RAM. The largest physical bounded allocation probe reported so far
covered **330,980 bytes** for a prior image. The full image and these angle
addresses have not been tested on physical hardware.
The [bounded calculator kit](hardware-angle-mode-probe.md) is ready to test
those three indicators separately from the full image.
The [named-file regression on this image](../../demo/flowce/evidence/flowevo-angle-named-regression.json)
also passed two-name Archive save/load, fresh boots, corrupt-latest fallback,
normal Quit, OS-handle release, and SmartPad restoration.

## Limits

The adapter reads private OS RAM offsets identified on one firmware build.
The validator establishes behavior in the emulator for three normal mode
changes; it does not test unusual flag combinations, mode changes while
FlowEVO is open, fresh physical boot, or other OS releases. The original
FlowCE source does not have the Evo Gradian setting; selecting it in Giac
and displaying `GRD` are Evo-specific port changes. Broader trigonometry,
graphs, steps, and CE visual parity still need comparison.
