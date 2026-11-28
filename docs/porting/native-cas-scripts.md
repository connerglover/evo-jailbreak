---
title: Add FlowEVO CAS scripts
sidebar_position: 9
---

# Add FlowEVO CAS scripts

The pinned standard FlowCE v2.4 release includes **File → Run Script**. In
FlowEVO's emulator build, that menu reads a text file from Evo Archive and
passes its contents to the original native `do_run()` and Giac code. This is
a way to package downloadable calculator math workflows while the larger app
port is under development. It is separate from native C/ASM app loading:
the script contains Giac expressions, and a CE `.8xp`, `.8xv`, or `.b84`
binary is not accepted as script text.

## Write a script

Use plain text with the `.py` extension expected by FlowCE's File menu. The
extension is a naming convention; FlowEVO does not import this file into the
Evo's MicroPython runtime. Separate multiple statements with semicolons:

```text
a:=2;
b:=3;
a+b
```

The [multi-line replay](../flowce/xip-script-multiline-trial.md) returned
`2, 3, 5` with LF and CRLF line endings. Without semicolons, the same lines
returned **Bad Argument Type**. The original script runner reads the entire
file before one `do_run()` call, so use FlowCE/Giac expression syntax rather
than assuming a Python statement is supported.

The [eight-command comparison](../flowce/xip-math-script-corpus.md) gives
checked examples of factorization, differentiation, integration, summation,
limits, matrix determinant, complex magnitude, and expansion. These are
specific successful cases. A separate [advanced CAS comparison](../flowce/xip-advanced-cas-parity.md)
checks one system, series, vector cross product, inequality, and numeric
formatting case. Neither is a complete language compatibility claim.
The [calculus application replay](../flowce/xip-calculus-applications.md)
also shows why case matters: `area(x,0,1)` gives `1/2`, while `area(X,0,1)`
gives `abs(X)` in both the pinned host and Evo guest.

## Package for the Evo Archive

From the repository root, create a file such as `MATH.py` and package it:

```powershell
python tools/pack_flowevo_script.py MATH.py `
  --filename MATH.py --file-id 900 --output .build/MATH.8mp2
```

The packer accepts a printable ASCII filename ending in `.py`, up to 32
bytes; a nonempty script up to 24,576 bytes without NUL; and a file ID from
900 through 999. Its generated MPY module is an **inert Archive carrier**.
FlowEVO's named-file adapter scans the Archive record, checks its CRC, and
exposes the script to the original File menu. Do not launch or
import the carrier as a Python program.

To reproduce the currently validated path, use the [guest emulator
validator](../flowce/xip-math-script-corpus.md#reproduce). It transfers each
carrier over guest USB, checks the exact Archive bytes and native file-read
counter, opens SmartPad and the original FlowCE File menu, traces the native
run entry, and checks normal Quit. The calculator itself has not yet reached
this File menu in a full-image hardware test: the first key on the splash
still causes **RAM Cleared**. Treat a packaged script as an emulator trial
until that launch failure is resolved and the same path is checked on OS
7.1.0.4421 hardware.

## Port a CE program deliberately

For a CE program made mostly of Giac or KhiCAS calculations, separate its
math expressions and data from CE-specific UI and file calls. Compare each
expression against the pinned host driver, then run it through the guest
File menu as above. Check the displayed answer, error, and saved state for
each command; variable case and formatting may differ even when the value
matches.

For a CE native C/ASM program, follow the [source-port guide](ce-apps.md):
its eZ80 instructions and CE OS calls require an ARM build and Evo service
adapters. The CAS script carrier is not a translation of native machine
code. The current [native-app SDK](../building/native-apps.md) covers small
ARM modules; the full FlowEVO image remains an experimental loader target.
