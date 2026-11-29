---
title: CAS scripts in the callback build
sidebar_position: 31
---

# CAS scripts in the callback build

The full FlowEVO callback image ran 25 pinned CAS and calculus scripts
through **File → Run script** in the TI-84 Evo OS 7.1.0.4421 emulator.
These are emulator observations. The full callback image has not run on the
owner's calculator.

## Reproduce

Build the callback image and run the [owned callback](owned-callback-fiber-trial.md)
and [single downloaded-script](callback-archive-script-trial.md) validators.
Then, from the repository root:

```powershell
python demo/flowce/validate_callback_math_scripts.py <evidence_dir>
python demo/flowce/validate_callback_math_scripts.py <evidence_dir> --group integer
python demo/flowce/validate_callback_math_scripts.py <evidence_dir> --group advanced
python demo/flowce/validate_callback_math_scripts.py <evidence_dir> --group applications
python demo/flowce/package_callback_trial.py <evidence_dir>
```

The validator starts each case with a fresh guest flash. It packs the
expression as `MATH.py` in a CRC-checked Archive carrier, sends that carrier
and `XIPSCAN.py` through guest USB, installs the callback, opens SmartPad,
and selects the script through the original File menu. It checks the native
file-read counter, result text, intact XIP image, saved session after Quit,
released OS allocation, and restored SmartPad slot. The first case also
traces the Thumb entry of native `do_run(const char*)` at `0x00e4d8e8`.

## Standard CAS results

| Downloaded script | Pinned host result | Emulator result |
| --- | --- | --- |
| `factor(X^4-1)` | `(x-1)*(x+1)*(x^2+1)` | `(X-1)*(X+1)*(X^2+1)` |
| `diff(sin(X),X)` | `cos(x)` | `cos(X)` |
| `integrate(sin(X),X)` | `-cos(x)` | `-cos(X)` |
| `sum(k,k,1,10)` | `55` | `55` |
| `limit(sin(X)/X,X,0)` | `1` | `1` |
| `det([[1,2],[3,4]])` | `-2` | `-2` |
| `abs(3+4*i)` | `5` | `5` |
| `expand((X+1)^3)` | `x^3+3*x^2+3*x+1` | `X^3+3*X^2+3*X+1` |

The comparison ignores letter case only. The integration result screen is
preserved here:

![FlowEVO callback integration script result](evidence/flowevo-callback-math-intsin.png)

The [compact result](../../demo/flowce/evidence/flowevo-callback-math-scripts.json)
records each script, output, carrier hash, and screenshot hash. The
[instruction trace](../../demo/flowce/evidence/flowevo-callback-math-scripts-native-trace.log)
records the native entry. Full states, flash and stage logs remain in the
ignored build directory.

## Integer boundaries, advanced CAS, and applications

The six integer cases returned `8388607`, `8388608`, `16777216`,
`2147483648`, `4294967296`, and `18446744073709551616` for `2^23-1`
through `2^64`. This covers both the CE 24-bit and ARM 32-bit boundaries
with exact results in the callback build.

The five advanced cases matched the pinned host strings for a two-variable
system (`X=2, y=1`), sine series, 3D cross product, quadratic inequality,
and `evalf(pi,10)` (`3.14159`). Variable letter case was the only allowed
text difference.

The six application cases returned exact results for area (`1/2`), volume
(`pi/3`), arc length (`sqrt(2)`), surface area (`pi*sqrt(2)`), average value
(`3`), and the uppercase `X` area control (`abs(X)`). The first four also
matched their pinned decimal forms after Up and the Forms key:

| Application | Decimal view |
| --- | --- |
| Area | `0.5` |
| Volume | `1.0472` |
| Arc length | `1.41421` |
| Surface area | `4.44288` |

![FlowEVO callback area script decimal view](evidence/flowevo-callback-area-decimal.png)

Across all 25 independent transfers, each case performed two native file
reads, retained the script and exact answer in Archive after Quit, restored
the original SmartPad slot, released its OS allocation, and reported zero
guest resets. The compact [integer](../../demo/flowce/evidence/flowevo-callback-math-scripts-integer.json),
[advanced](../../demo/flowce/evidence/flowevo-callback-math-scripts-advanced.json),
and [application](../../demo/flowce/evidence/flowevo-callback-math-scripts-applications.json)
reports record individual outputs, hashes, and decimal checks.

## Limits

The host reference comes from the pinned FlowCE v2.4 source build, not an
observed CE calculator screen. This trial uses 25 single-expression
scripts. It does not cover all Giac commands, malformed or long scripts,
storage pressure, interruption, CE visual parity, or physical execution of
the callback image. The callback build's physical first-key behavior remains
unverified; earlier direct-mode full-image variants cleared RAM on the
owner's calculator.
