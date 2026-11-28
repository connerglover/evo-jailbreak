---
title: Splash exit isolation
sidebar_position: 51
---

# Splash exit isolation

The first [physical full-image trial](hardware-full-image-launch-trial.md)
reached the FlowEVO splash, then a key caused `RAM Cleared`. The cause is
unknown. This controlled diagnostic changes **one four-byte Thumb call** in
that image: `BL focus_splash_exit` at linked address `0x00f1df68` becomes two
Thumb NOPs. The rest of the native image bytes are identical. If the
physical editor appears with this variant, the removed call or its effects
are implicated; if RAM still clears, the failure lies elsewhere or involves
more than that call. This is a test of a hypothesis, not a fix.

The owner reported that `GIACTXT MPY` remained listed under **Mem
Management/Delete → Python Programs** after the RAM clear, although PRGM
listed no Python programs. The original carrier may use most of the
calculator's available Archive space. The diagnostic uses a different name
and requires removing the old carrier before transferring it.

## Optional calculator procedure

This procedure ran once on hardware and again cleared RAM at the first key.
**Do not repeat it.** The steps below record what was tested.

1. Confirm usual SmartPad opens on OS **7.1.0.4421**. Keep the original
   [`GIACTXT.8mp2`](../../deliver/FLOWXFER/GIACTXT.8mp2) on your computer.
   In **Mem Management/Delete**, remove only `GIACTXT MPY` to free its space.
2. With WebTILP, send
   [`GIACSKP.8mp2`](../../deliver/FLOWSKIP/GIACSKP.8mp2), a 2,025,399-byte
   module. Send [`SKIPRUN.py`](../../deliver/FLOWSKIP/SKIPRUN.py) as a Python
   program.
3. Run **SKIPRUN**. Expect **`NATIVE 42`**. Stop if any other number or
   error appears; do not open SmartPad in that case.
4. Quit Python and open **SmartPad**. Expect the same FlowEVO splash. Press
   **5** once. Record whether the editor appears or the calculator resets.
5. If the editor appears, press **2nd + Y=** to quit FlowEVO. Check that
   usual SmartPad returns, leave it with **Y= / Quit**, and reopen it once.
   Report each observed result. If RAM clears again, stop without repeating
   the test.

The control change is recorded in the
[manifest](../../deliver/FLOWSKIP/manifest.json): original image SHA-256
`4321a33f0a4ea323069a0d117a81b82adc00e50228800c78f1b33975b795ada8`,
patched image SHA-256
`73891fc9610fbfc60d7dd1671da7ec90f9a7291a73f882a0d4f536ce814a9f49`.
The installer scans for the patched image's own hash and installs a SmartPad
hook only for that image at a 4-byte-aligned Archive address.

## Reproduce in the emulator

From the repository root, with the same OS-owned XIP run as the
[full-image trial](hardware-full-image-launch-trial.md):

```powershell
python demo/flowce/build_splash_exit_isolation.py `
  .build/flowce/giac-guest-<run-id>
python demo/flowce/validate_splash_exit_isolation.py `
  .build/flowce/giac-guest-<run-id>
```

The builder verifies the physically tried source image and original carrier,
checks the exact call bytes, patches only those four image bytes, and packages
the module and 332-byte installer. The validator sends both deliverables by
guest USB, installs the hook, shows the
[splash](evidence/flowevo-splash-bypass-splash.png), presses **5**, reaches the
[editor](evidence/flowevo-splash-bypass-editor.png), quits normally, and
reopens [usual SmartPad](evidence/flowevo-splash-bypass-reopen.png). The
[result](../../deliver/FLOWSKIP/validate.json) records zero guest resets and
release of the one OS-owned allocation.
The [control trace](../../deliver/FLOWSKIP/control-exit-trace.log) enters
`focus_splash_exit`; the
[patched trace](../../deliver/FLOWSKIP/bypass-exit-trace.log) does not.

On 2026-11-28, the owner reported **`NATIVE 42`**, the FlowEVO splash,
then **`RAM Cleared` after pressing 5**. The calculator returned to normal
Home afterward. This result rules out the initial `focus_splash_exit` call
**by itself** as a sufficient explanation for the reset. It does not identify
the failing later operation. The patched and unpatched images both reach the
editor in the emulator, so the emulator still misses the physical failure.
