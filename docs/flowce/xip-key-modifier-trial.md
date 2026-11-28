---
title: Direct keypad modifier trial
sidebar_position: 44
---

# Direct keypad modifier trial

The direct SmartPad callback now keeps FlowCE's 2nd, alpha, and alpha-lock
state. The key positions come from the Evo OS 7.1.0.4421 keypad audit;
the state transitions and returned codes follow pinned FlowCE v2.4
`k_csdk.c`. This matters because the Evo's alpha letter positions differ
from the TI-84 Plus CE's. `GetSetupSetting(0x14)`, `os_key_flags()`,
`lock_alpha()`, `reset_kbd()`, and `handle_f5()` share this state rather
than returning diagnostic placeholders.
The original `get_filename()` calls `lock_alpha()` before its name editor.
To enter a **numeric** filename there, press Alpha once to unlock, then the
digit. The named-session replay now follows that path.

## Reproduce

Build the [OS-owned XIP image](xip-archive-named-trial.md#reproduce), then run:

```powershell
python demo/flowce/validate_pic_owned_data.py .build/flowce/giac-guest-<run-id>
python demo/flowce/validate_xip_modifiers.py .build/flowce/giac-guest-<run-id>
python demo/flowce/validate_xip_archive_named.py .build/flowce/giac-guest-<run-id>
```

The modifier replay starts from the original FlowCE console after three
calculations. It presses 2nd and sin, then alpha and sin, double alpha and
Math, 2nd and sin, then alpha to unlock. After **each** key, it reads the
native return code and modifier bytes from guest RAM and requires exactly
one new `getkey()` return. The checked sequence is:

| Keys | Returned code | State after key |
| --- | ---: | --- |
| 2nd, sin | 30006, 145 (`asin`) | 2nd consumed |
| alpha, sin | 30007, 101 (`e`) | alpha consumed |
| alpha, alpha, Math | 30007, 30007, 97 (`a`) | alpha lock active |
| 2nd, sin | 30006, 69 (`E`) | locked uppercase active |
| alpha | 30007 | lock cleared |

The [checked guest result](../../demo/flowce/evidence/flowevo-key-modifiers.json)
records the individual return counts and state bytes. The [captured screen](evidence/flowevo-key-modifiers.png)
shows the original FlowCE editor receiving the shifted and alpha characters,
with its alpha-lock status indicator.
The modifier-only guest image was **2,024,516 bytes** and its OS-owned mutable
allocation was **331,004 bytes**. The existing physical allocator probe
covered 330,980 bytes for the preceding image, so it does not establish
allocation of this build on the calculator.
The [named-file regression](../../demo/flowce/evidence/flowevo-key-modifier-named-regression.json)
also passed with this image: numeric Save as, two distinct filenames, both
fresh-boot loads, corrupt-latest fallback, normal Quit, firmware OS-handle
release, unchanged XIP executable, and usual SmartPad restoration.

## Limits

This is an **emulator** check of selected modifier transitions and two Evo
letter positions. The 26-position mapping is grounded in the sibling
emulator's OS keypad milestone audit, but this replay does not press all 26.
It does not establish hardware behavior of direct polling inside SmartPad,
OS callback-mode modifier state, repeats, held keys, ON/power, every shifted
legend, or the complete FlowCE keyboard. The native image remains a
diagnostic, not a physical installer.
