<div align="center">

# TI-84 Evo jailbreak

**Native code and unsigned App research for TI-84 Evo OS 7.1.0.4421.**

<img src="https://img.shields.io/badge/target-TI--84%20Evo%207.1.0.4421-b45309?style=flat-square" alt="TI-84 Evo OS 7.1.0.4421" />
<img src="https://img.shields.io/badge/status-research-b45309?style=flat-square" alt="Research project" />

[Features](#-features) · [Build](#-build) · [Documentation](#-documentation)

<img src="docs/assets/custom-icon-emulator.png" width="320" alt="Emulator Home screen with EvoColor's cyan diamond icon" />

</div>

> [!IMPORTANT]
> This is layout-specific research. The installed GCFIXB hook passed physical GarbageCollect, Apps-list, RAM-reset, and power-cycle checks. The EVOP SDK runner remains emulator-tested. Guarded physical stages now reach `GDNEXT 82` after GD17. Supply your own TI firmware.

## ✨ Features

| Capability | Evidence |
| --- | --- |
| Native Thumb entry from the Python app | `NATIVE 42` reported on hardware; instruction trace in the emulator. |
| Unsigned EvoColor and SmartPad launch from Archive | Both survived RAM resets and ordinary power cycles on the owner's calculator. The boot hook registers them after secure boot; it does not change TI signature verification. |
| Custom 64 × 64 RGB565 Home icon | Cyan diamond appeared on hardware; selected cyan and idle blue were sampled on the device after GarbageCollect. |
| Archive preservation checks | Read-only hardware exports matched ten saved user variables and six App payloads after the icon upgrade. |
| EVOP program runner | Emulator prototype supports archived programs, updates, removal, and guest GarbageCollect. Hardware validation remains open. |

## 🔨 Build

Install Python 3 and the Arm GNU Toolchain, then build the minimal native loader:

```powershell
python tools/build.py payload/answer.c --output deliver/NATIVE.py
```

The emulator requires your own OS bundle at `info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2` and the sibling `../ti84evo-emu` checkout. For EasyData relocation, install Capstone 5 with `python -m pip install -r requirements-relocation.txt`.

## 📚 Documentation

| Guide | Covers |
| --- | --- |
| [Exploit](docs/EXPLOIT.md) | Entry path and layout checks |
| [Hardware log](docs/HARDWARE.md) | Device results, Archive preservation, and current GC trial |
| [GD11 recovery](docs/V7_GD11_PHYSICAL_RESULT.md) | Physical result, one-use boundary, and GD12 gate |
| [GD12 continuation](docs/V7_GD12_PHYSICAL_RESULT.md) | Physical stage, Archive checks, and GD13 boundary |
| [GD13 continuation](docs/V7_GD13_PHYSICAL_RESULT.md) | Physical stage, Archive checks, and GD14 boundary |
| [GD14 continuation](docs/V7_GD14_PHYSICAL_RESULT.md) | Physical stage, Archive checks, and GD15 boundary |
| [GD15 continuation](docs/V7_GD15_PHYSICAL_RESULT.md) | Physical stage, Archive checks, and GD16 boundary |
| [GD16 continuation](docs/V7_GD16_PHYSICAL_RESULT.md) | Physical stage, Archive checks, and GD17 boundary |
| [GD17 continuation](docs/V7_GD17_PHYSICAL_RESULT.md) | Physical stage, Archive checks, and GD18 boundary |
| [Icons](docs/ICONS.md) | PNG format, native-looking design, and focus colors |
| [SDK](sdk/README.md) | EVOP ABI, build steps, and emulator limits |
| [Research status](docs/RESEARCH.md) | Confirmed behavior and open work |
| [Reference](docs/REFERENCE.md) | Detailed commands and validators |

Source-built Apps accept `--icon-png` through `tools/build_segmented_app_installer.py`; the installer needs a freshly validated Archive layout. Earlier app shells and FlowEVO are preserved at Git tag `archive/pre-exploit-only-2026-12-26`.

## 📄 License

No license is published. Texas Instruments and TI-84 are trademarks of Texas Instruments. This project is not affiliated with or approved by TI.
