---
title: Function and editor key chords
sidebar_position: 45
---

# Function and editor key chords

The direct keypad adapter now returns pinned standard FlowCE v2.4 codes for
Alpha plus the five top-row keys, 2nd plus X,T,θ,n, and 2nd plus PRGM. The
first five produce FlowCE's F11–F15 bank. The other two produce the equation
template and F15 codes used by the original `k_csdk.c`. The Evo matrix
positions come from the OS 7.1.0.4421 keypad audit; these codes are FlowCE
application inputs, not Evo OS scan codes.

## Reproduce

Build the direct, OS-owned XIP image with the flags in the
[RTC trial](xip-rtc-set-trial.md#reproduce), then run:

```powershell
python demo/flowce/validate_pic_owned_data.py .build/flowce/giac-guest-<run-id>
python demo/flowce/validate_xip_key_chords.py .build/flowce/giac-guest-<run-id>
python demo/flowce/validate_xip_modifiers.py .build/flowce/giac-guest-<run-id>
```

The chord replay starts seven independent copies of the original editor
state, after its three calculation smoke test. Each copy receives exactly
two keys through the guest keypad. It reads `evo_input_last_code`, the native
return counter, and the modifier bytes from OS-owned guest RAM. It requires
two returns, the expected code, and consumed modifiers; the guest runner
requires zero resets at every stage.

| Chord | FlowCE code |
| --- | ---: |
| Alpha + Y=, WINDOW, ZOOM, TRACE, GRAPH | 30919–30923 (F11–F15) |
| 2nd + X,T,θ,n | 31100 (equation template) |
| 2nd + PRGM | 30923 (F15) |

The [checked result](../../demo/flowce/evidence/flowevo-key-chords.json) is
for image SHA-256 `f1ff3943af631be7fa4dfaa5443bd854fce04f891a04c2ce80b6618ad854103e`.
The image was 2,025,932 bytes, archived at `0x00e11600`, and requested
431,104 bytes of OS-owned RAM. The existing modifier replay and the
clock-setting UI replay also passed on the same image, and the latter quit
back to usual SmartPad. This is emulator evidence. The large-image first-key
path has reset RAM on physical hardware in earlier variants, so this build
is not a physical installer and the chord behavior is unproven there.
