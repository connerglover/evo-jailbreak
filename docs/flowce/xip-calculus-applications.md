---
title: Calculus application script replay
sidebar_position: 58
---

# Calculus application script replay

The pinned standard FlowCE v2.4 implements area, volume of revolution, arc
length, surface area, and average value as application commands. This replay
sent each command as a separate named script through the Evo guest USB
receiver, selected it in FlowEVO's original **File → Run Script** menu, and
compared native Giac's result with the pinned host driver.

| Command | Exact result, host and guest | Decimal form, host and guest |
| --- | --- | --- |
| `area(x,0,1)` | `1/2` | `0.5` |
| `volume(x,0,1,y=0)` | `pi/3` | `1.0472` |
| `arclength(x,0,1)` | `sqrt(2)` | `1.41421` |
| `surfacearea(x,0,1,y=0)` | `pi*sqrt(2)` | `4.44288` |
| `average(x^2,0,3)` | `3` | no separate decimal form checked |

The guest showed each exact answer after running the script. For the first
four, **Up, then F4** moved to the history/form view and changed the stored
answer to the same decimal form the host driver reports. The [record](../../demo/flowce/evidence/flowevo-calculus-applications.json)
contains the exact console strings and both screen hashes, plus the carrier
hashes and Archive read counts. The [native trace](../../demo/flowce/evidence/flowevo-calculus-applications-native-trace.log)
entered relocated Thumb `do_run()` at `0x00e4c418` for the area case. Normal
Quit released the OS allocation and reopened usual SmartPad; every guest
stage reported zero resets.

![Exact area result](evidence/flowevo-calculus-area-exact.png)

![Area result after F4](evidence/flowevo-calculus-area-decimal.png)

The pinned application parser names its variable lowercase `x`. A control
script `area(X,0,1)` returned `abs(X)` in both the host build and FlowEVO.
Downloaded application scripts should use lowercase `x` where the command
expects the integration variable. The original
[application card replays](xip-application-cards.md) now check that the
calculator's X/T/θ key inserts that lowercase `x` in all six cards. The pinned `run_script()` calls `do_run()`
without first adding a script-input history line. In this replay, the
history/form view therefore labels the new answer with the preceding seeded
expression `(2+3)*2`; the result itself changes from `1/2` to `0.5`. This
is a source-path observation, not a captured CE-device UI comparison.

## Reproduce

Build the 200 KB OS-owned XIP scanner image with the
[memory-trial instructions](xip-memory-pressure-trial.md#reproduce-the-200-kb-result),
then run:

```powershell
python demo/flowce/validate_xip_math_scripts.py `
  .build/flowce/giac-guest-<run-id> --group applications
```

For the pinned host exact and decimal forms, build the
[Phase 0 host driver](phase-0.md#reproduce), then run:

```powershell
wsl -d Ubuntu -- bash -lc 'ASAN_OPTIONS=detect_leaks=0 /home/conner/flowce-phase0-host/bin/hostgiac-phase0 -p -k -F -e "area(x,0,1)" -e "volume(x,0,1,y=0)" -e "arclength(x,0,1)" -e "surfacearea(x,0,1,y=0)" -e "average(x^2,0,3)" -e "area(X,0,1)"'
```

The checked host binary SHA-256 was
`9f4a0035e06a1b57a33105a6fb1ee83f9af5aa7c9cd44b9ba840748ffcdbc660`;
the guest image SHA-256 was
`1ba0910a38ed0a00767852628d8154346a779b55e2b3b5a1e3e9d00fb4c21886`.
These are five examples and one case-sensitivity control through the script
route. All six original application cards also have separate keypad replays.
First and final worked-step pages and all four Area pages have a
[separate replay](xip-application-steps.md). Other bounds/functions, the
other cards' intervening worked-step content, CE screen parity, and physical
full-image execution remain open.
