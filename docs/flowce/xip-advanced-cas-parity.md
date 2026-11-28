---
title: Advanced CAS script parity
sidebar_position: 57
---

# Advanced CAS script parity

The pinned standard FlowCE v2.4 includes systems of equations, series,
vectors, inequalities, and decimal evaluation. Five representative commands
were compared with the pinned host driver, then sent individually through the
Evo guest USB receiver and FlowEVO's original **File → Run Script** menu.
Native `do_run()` and Giac produced these results in the emulator:

| Command | Pinned host result | Evo guest result |
| --- | --- | --- |
| `solve([X+y=3,X-y=1],[X,y])` | `x=2, y=1` | `X=2, y=1` |
| `series(sin(X),X,0,5)` | `x-x^3/6+x^5/120+O(x^6)` | `X-X^3/6+X^5/120+O(X^6)` |
| `cross([1,0,0],[0,1,0])` | `[0, 0, 1]` | `[0, 0, 1]` |
| `solve(X^2<4,X)` | `-2<x<2` | `-2<X<2` |
| `evalf(pi,10)` | `3.14159` | `3.14159` |

The variable's display case is the only text difference in these five
results. The host command used lowercase `x` for the reference cases. The
[record](../../demo/flowce/evidence/flowevo-advanced-cas.json) pins the
guest's exact console text, script carrier hashes, file-read counts, screen
hashes, and XIP image hash. The [native trace](../../demo/flowce/evidence/flowevo-advanced-cas-native-trace.log)
entered relocated Thumb `do_run()` at `0x00e4c418` for the system case.
Normal Quit released the OS allocation and reopened usual SmartPad; every
stage reported zero guest resets.

![FlowEVO solved two equations](evidence/flowevo-advanced-cas-system.png)

## Reproduce

Build the 200 KB OS-owned XIP scanner image as in the
[memory trial](xip-memory-pressure-trial.md#reproduce-the-200-kb-result),
then run:

```powershell
python demo/flowce/validate_xip_math_scripts.py `
  .build/flowce/giac-guest-<run-id> --group advanced
```

The pinned host output can be regenerated with the
[Phase 0 driver](phase-0.md#reproduce):

```powershell
wsl -d Ubuntu -- bash -lc 'ASAN_OPTIONS=detect_leaks=0 /home/conner/flowce-phase0-host/bin/hostgiac-phase0 -p -k -e "solve([x+y=3,x-y=1],[x,y])" -e "series(sin(x),x,0,5)" -e "cross([1,0,0],[0,1,0])" -e "solve(x^2<4,x)" -e "evalf(pi,10)"'
```

The host binary SHA-256 was
`9f4a0035e06a1b57a33105a6fb1ee83f9af5aa7c9cd44b9ba840748ffcdbc660`;
the guest image SHA-256 was
`1ba0910a38ed0a00767852628d8154346a779b55e2b3b5a1e3e9d00fb4c21886`.
This is an emulator result for five commands, not a CE-device screen
comparison or proof that every command in these categories works. The full
image still has not passed its first key on physical Evo hardware.
