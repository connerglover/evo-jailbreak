---
title: Native Evo shifted-key meanings
sidebar_position: 46
---

# Native Evo shifted-key meanings

The Evo OS's own calculator editor is a useful reference for interpreting
SmartPad callback tokens. The [guest replay](../../demo/flowce/validate_os_shift_meanings.py)
starts from a saved Home state, opens Calculator, then presses each 2nd
combination in a separate copy of guest flash. It compares screenshots
outside the changing status bar and requires zero guest resets.

```powershell
python demo/flowce/validate_os_shift_meanings.py <evidence_dir>
```

| Guest key | Callback token | Native Calculator result | FlowEVO action |
| --- | --- | --- | --- |
| 2nd+subtract | `0xe412` | `[` | Insert `[` |
| 2nd+plus | `0xe413` | `]` | Insert `]` |
| 2nd+multiply | `0xe40f` | Euler `e` | Insert `e` |
| 2nd+divide | `0xe40d` | `π` | Insert `pi` |
| 2nd+`r3c6` | `0xe038` | Angle menu | Unmapped; needs a FlowCE menu decision |
| 2nd+`r5c6` | `0xe036` | Matrix menu | Unmapped; needs a FlowCE menu decision |
| 2nd+`r6c1` | `0xe035` | Memory menu | Unmapped; needs a FlowCE menu decision |
| 2nd+Clear | `0xe106` | No visible change from an empty editor | Unmapped; behavior still unclear |

The stock menu screenshots are [Angle](evidence/flowevo-os-angle-menu.png),
[Matrix](evidence/flowevo-os-matrix-menu.png), and
[Memory](evidence/flowevo-os-memory-menu.png).

The [compact result](../../demo/flowce/evidence/flowevo-os-shift-meanings.json)
pins nine stock-OS screens, including the scientific `E` token from
2nd+comma. The current FlowEVO callback mapping was corrected after the
native editor showed that its earlier 2nd+multiply/2nd+subtract bracket
shortcut used the wrong Evo keys.
The corrected callback replay evaluates `sin(π/2) → 1` through 2nd+divide.

![Left bracket from 2nd+subtract](evidence/flowevo-os-left-bracket.png)

![Right bracket from 2nd+plus](evidence/flowevo-os-right-bracket.png)

![Euler e from 2nd+multiply](evidence/flowevo-os-euler-e.png)

![Pi from 2nd+divide](evidence/flowevo-os-pi.png)

These tokens and menus are observed in the emulator with firmware
7.1.0.4421. The exact callback token stream and key legends have not been
confirmed on physical hardware. The three OS menus cannot simply be
forwarded into FlowCE's own event loop without a defined equivalent UI.
