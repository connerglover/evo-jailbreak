---
title: Multiline scripts and recovery in the callback build
sidebar_position: 32
---

# Multiline scripts and recovery in the callback build

This emulator trial runs downloaded FlowCE scripts through the full
callback-fiber FlowEVO image on TI-84 Evo OS 7.1.0.4421. The full image has
not run on physical hardware.

## Reproduce

After building the image and running the [callback](owned-callback-fiber-trial.md),
[single-script](callback-archive-script-trial.md), and
[CAS corpus](callback-math-script-corpus.md) validators, run:

```powershell
python demo/flowce/validate_callback_multiline_script.py <evidence_dir>
python demo/flowce/package_callback_trial.py <evidence_dir>
```

The validator sends each script as a distinct CRC-checked Archive carrier
through guest USB, reinstalls the scanner on fresh guest flash, opens
SmartPad, and uses the original File menu to run `MULTI.py`. It checks native
file reads, the intact XIP image, saved session, OS allocation release,
SmartPad slot restoration, and zero guest resets. The LF case also traces
native `do_run(const char*)` at `0x00e4d8e8`.

## Results

| Source | Result |
| --- | --- |
| `a:=2;` LF `b:=3;` LF `a+b` | `2, 3, 5` |
| Same script with CRLF | `2, 3, 5` |
| Same lines without semicolons | `Bad Argument Type` within Giac's error text |

![FlowEVO callback multiline result](evidence/flowevo-callback-multiline-result.png)

After the malformed script, the same callback session accepted `1+1` and
returned `2`. Quit saved that recovery answer, released the OS allocation,
and restored usual SmartPad. The error screen is preserved here:

![FlowEVO callback script error](evidence/flowevo-callback-multiline-error.png)

The [compact result](../../demo/flowce/evidence/flowevo-callback-multiline.json)
and [native trace](../../demo/flowce/evidence/flowevo-callback-multiline-native-trace.log)
are committed. Flash images and full emulator state remain in the ignored
build directory.

## Limits

This checks three short scripts and one recovery calculation. It does not
cover every script syntax, larger transfers, storage pressure, interrupted
execution, CE screen parity, or physical full-image behavior. The earlier
direct-mode full image cleared RAM after its first physical key; the callback
build still awaits a calculator test.
