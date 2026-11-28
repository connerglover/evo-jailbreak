---
title: Downloaded CAS script comparison
sidebar_position: 55
---

# Downloaded CAS script comparison

This emulator trial extends the pinned FlowCE v2.4 math comparison beyond the
initial nine-case corpus. Eight native Giac commands were packaged as separate
`MATH.py` script records, sent through the Evo guest USB receiver, selected in
FlowEVO's original **File → Run Script** menu, and evaluated by `do_run()`.
The `.py` extension is the original FlowCE script convention here. The text
is not run by MicroPython.

| Script text | Pinned host result | Evo guest result |
| --- | --- | --- |
| `factor(X^4-1)` | `(x-1)*(x+1)*(x^2+1)` | `(X-1)*(X+1)*(X^2+1)` |
| `diff(sin(X),X)` | `cos(x)` | `cos(X)` |
| `integrate(sin(X),X)` | `-cos(x)` | `-cos(X)` |
| `sum(k,k,1,10)` | `55` | `55` |
| `limit(sin(X)/X,X,0)` | `1` | `1` |
| `det([[1,2],[3,4]])` | `-2` | `-2` |
| `abs(3+4*i)` | `5` | `5` |
| `expand((X+1)^3)` | `x^3+3*x^2+3*x+1` | `X^3+3*X^2+3*X+1` |

Only the variable's display case differs in these eight results. The host
values came from the pinned Giac host driver with `-p -k -e`, which follows
FlowCE's `do_run()` calculation path. The host executable used here has SHA-256
`9f4a0035e06a1b57a33105a6fb1ee83f9af5aa7c9cd44b9ba840748ffcdbc660`.

The [machine-readable record](../../demo/flowce/evidence/flowevo-math-scripts.json)
contains the carrier and screen hashes, file-read counts, console results, and
the XIP image hash. For the factorization case, the [native trace](../../demo/flowce/evidence/flowevo-math-scripts-native-trace.log)
reached relocated Thumb `do_run()` at `0x00e4c418`. Normal Quit released the
OS allocation, and reopening SmartPad displayed its usual screen. Every stage
reported zero guest resets. The checked image SHA-256 was
`1ba0910a38ed0a00767852628d8154346a779b55e2b3b5a1e3e9d00fb4c21886`.

![FlowEVO result for the sine integral](evidence/flowevo-math-scripts-intsin.png)

## Reproduce

Build the OS-owned XIP scanner image with a 200 KB heap using the
[memory-trial instructions](xip-memory-pressure-trial.md#reproduce-the-200-kb-result),
then use the printed run directory:

```powershell
python demo/flowce/validate_xip_math_scripts.py `
  .build/flowce/giac-guest-<run-id>
```

For an independent host result, build the pinned host Giac driver as in
[Phase 0](phase-0.md#reproduce), then run:

```powershell
wsl -d Ubuntu -- bash -lc 'ASAN_OPTIONS=detect_leaks=0 /home/conner/flowce-phase0-host/bin/hostgiac-phase0 -p -k -e "factor(x^4-1)" -e "diff(sin(x),x)" -e "integrate(sin(x),x)" -e "sum(k,k,1,10)" -e "limit(sin(x)/x,x,0)" -e "det([[1,2],[3,4]])" -e "abs(3+4*i)" -e "expand((x+1)^3)"'
```

This comparison proves only these eight calculations and their guest delivery
path in the emulator. It does not establish visual identity with a running CE
release or execution of this full image on physical Evo hardware. The physical
full-image trials still clear RAM after the first splash key, so these File
menu calculations have not been reached on the calculator.
