---
title: Native expression template replay
sidebar_position: 64
---

# Native expression template replay

The pinned standard FlowCE editor creates two-dimensional templates when the
calculator keys request a root, power, or fraction. The
[guest replay](../../demo/flowce/validate_xip_editor_templates.py) starts from
the OS-owned XIP FlowEVO image on Evo OS 7.1.0.4421, sends Evo keypad events,
and checks the original editor and native Giac result:

| Evo key sequence | FlowCE console expression | Result |
| --- | --- | --- |
| 2nd, square, 2, Right, Enter | `sqrt(2)` | `sqrt(2)` |
| 2, power, 3, Right, +, 1, Enter | `2^(3)+1` | `9` |
| 1, divide, 2, Right, +, 1, Enter | `(1)/(2)+1` | `3/2` |

Right leaves the template before the following operator or evaluation. The
screens below show the original FlowCE math layout drawn by native ARM code.

![FlowEVO square root result](evidence/flowevo-editor-root-two.png)
![FlowEVO fraction sum result](evidence/flowevo-editor-fraction-sum.png)

The [result record](../../demo/flowce/evidence/flowevo-editor-template-parity.json)
checks exact console strings, reviewed screenshot hashes, zero guest resets,
unchanged XIP image bytes, no new placeholder service calls, normal Quit, and
release of the OS allocation. This demonstrates these three editor routes in
the emulator. It does not establish all selection, movement, templates, CE
screen parity, or physical calculator safety. The full-image first-key RAM
clear reported on hardware remains unresolved.

## Reproduce

Build the OS-owned native image with the flags and command in the
[direct OS matrix trial](xip-native-os-matrix-trial.md#reproduce). Use its
printed run directory:

```powershell
$run = '.build/flowce/giac-guest-<printed-run-id>'
python demo/flowce/validate_pic_owned_data.py $run
python demo/flowce/validate_xip_editor_templates.py $run
```

The script writes its JSON, guest logs, state files, flash copies, and PNGs
under that run directory. The retained result record and screenshots above
were made with image SHA-256
`2ffeb6565fbbeaab74ba8e2581e5b93f66a16c5a549fc5aed6b4070b76a8dbc6`.
