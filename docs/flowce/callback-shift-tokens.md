---
title: Shifted keys in the callback build
sidebar_position: 45
---

# Shifted keys in the callback build

SmartPad sends a completed token for many 2nd-key combinations. FlowEVO
must translate that token into the pinned FlowCE v2.4 key code before the
original editor or menu sees it. This page records emulator evidence for
OS 7.1.0.4421, not a physical keypad result.

## Reproduce

Build the [owned callback image](owned-callback-fiber-trial.md), then run:

```powershell
python demo/flowce/validate_callback_shift_tokens.py <evidence_dir>
```

The [initial 45-position audit](../../demo/flowce/evidence/flowevo-callback-shift-audit-before.json)
found 38 unmapped shifted tokens in the preceding image. The adapter now
maps 34 of those and corrects two previously mapped operator tokens after
checking the [stock Evo editor](os-shift-meanings.md). The
[validated result](../../demo/flowce/evidence/flowevo-callback-shift-tokens.json)
records each matrix position, completed OS token, returned FlowCE code, and
unmapped count. Each checked chord returned the expected code with zero
unmapped events and zero guest resets.

The replay also checked visible behavior: 2nd+1 inserted FlowCE's `Y1`
shortcut, and 2nd+Sin inserted `arcsin( )`; entering zero evaluated native
`asin(0) → 0`. With the corrected 2nd+divide mapping, it also evaluated
`sin(π/2) → 1`. Normal Quit released the OS allocation and restored SmartPad
after both calculations.

![Y1 inserted with 2nd+1](evidence/flowevo-callback-y1-key.png)

![Inverse sine result](evidence/flowevo-callback-inverse-sine.png)

![Pi key used in sine of pi over two](evidence/flowevo-callback-pi-result.png)

## Remaining input work

The audit left four completed tokens unmapped: `0xe038` (Angle menu),
`0xe036` (Matrix menu), `0xe035` (Memory menu), and `0xe106` (no visible
change in the empty stock editor). Their FlowCE behavior needs a defined
menu or command route. Three tested chords produced no new
callback event in this starting screen. The audit excludes 2nd itself,
2nd+MODE, and 2nd+Alpha, and does not cover held keys, quick repeats,
third-party keyboard layouts, or physical behavior. More menus and
expressions must be checked before claiming full key parity.
