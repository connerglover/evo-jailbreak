---
title: FlowEVO keyboard bridge
sidebar_position: 20
---

# FlowEVO keyboard bridge

The native Evo keyboard adapter now provides FlowCE's `GetKey()` and
`getkey()` entry points. A SmartPad callback places a key press in a bounded
queue, resumes the application fiber, and lets a blocking `GetKey()` return a
FlowCE key code. This is the input service needed by the upstream console and
`main1()` loop; the guest probe still calls it from a small integration loop,
not from those upstream functions.

## Reproduce

```powershell
python demo/flowce/link_phase3.py --compile-all
python demo/flowce/probe_phase3_guest.py --ce-input
python demo/flowce/probe_main_link.py
```

The first probe builds an address-fixed Archive image, sends it through guest
USB, opens SmartPad, and enters `1+1` using calculator keys. The passing image
was **1,260,388 bytes** at `0x00ecc468`. Native traces reached `GetKey()`,
`getkey()`, the fiber yield, Giac, and FlowCE's answer pipeline. The keyboard
service returned four codes; the final one was `KEY_CTRL_EXE` (`30201`). It
counted five waits, five yields, four resumes, zero dropped or unmapped keys,
and zero observed stack-frame errors. Giac returned `2`, and the original
SmartPad callback slot was restored. The ignored evidence directory is
`.build/flowce/giac-guest-8kmxz79r/`.

The [main-loop link audit](main-link-audit.md) now includes this keyboard
object. It reduced unique missing symbols from 39 to 34 at that stage; the
[clock adapter](clock-adapter.md) subsequently reduced them to 31. The
[shared fiber service](main-fiber.md) now supplies `evo_input_yield`, leaving
30 missing symbols. The [diagnostic main-loop image](main-startup-diagnostic.md)
now wires the actual `main1()` entry to that scheduler and confirms one
returned key. Its host lifecycle does not survive that key, and it still has
missing services.

## Current boundary

The adapter maps the observed ordinary Evo key tokens to FlowCE characters
and control codes. Its successful route proves digits, `+`, and Enter across
four callbacks. It does not establish full key parity: Evo's OS handles 2nd
and alpha before the callback, and the modifier, lock, held-key, ON, menu,
and power interactions still require complete mapping and tests.
`GetSetupSetting`, direct keyboard scans, and key-down state remain unresolved
in the full link. An unknown token currently returns FlowCE's no-op code and
increments a diagnostic counter; it is not silently treated as a valid key.

The fiber stack at `0x20160000`, Archive image address, and event behavior
are emulator trials. This diagnostic image is not a physical hardware
installer.
