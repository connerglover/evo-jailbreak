<div align="center">

<h1>TI-84 Evo jailbreak</h1>

**Native code and unsigned App research for TI-84 Evo OS 7.1.0.4421.**

<img src="https://img.shields.io/badge/target-TI--84%20Evo%207.1.0.4421-b45309?style=flat-square" alt="TI-84 Evo OS 7.1.0.4421" />
<img src="https://img.shields.io/badge/status-research-b45309?style=flat-square" alt="Research project" />

[Features](#-features) · [Quick start](#-quick-start) · [Custom icons](#-custom-icons) · [Building](#-building) · [Documentation](#-documentation)

<img src="docs/assets/custom-icon-emulator.png" width="320" alt="Emulator Home screen showing EvoColor's original cyan diamond icon on the fifth row" />

<sub>Custom EvoColor icon in the emulator; this icon has not been installed on hardware.</sub>

</div>

> [!IMPORTANT]
> This targets **OS 7.1.0.4421** and is not a general calculator installer. The installed physical Apps have survived RAM resets and power cycles, but Archive compaction has not been validated for them. **Do not run GarbageCollect on the tested calculator.** TI firmware is supplied locally under ignored `info/`; none is distributed here.

## ✨ Features

- **Native entry:** `deliver/NATIVE.py` runs Thumb code from the Python app. The owner reported `NATIVE 42` on hardware; the emulator has an instruction trace.
- **Persistent unsigned Apps:** EvoColor and a relocated SmartPad copy opened on the owner's calculator after two OS RAM resets and an ordinary power cycle. The boot hook registers them **after** secure boot; it does not make the OS updater or signature verifier accept their images.
- **Custom Home icons:** A source-built App can carry a 64×64 PNG icon with up to 256 RGB565 colors. The emulator displayed the original cyan-diamond example pixel for pixel after cold boot and two RAM resets. This icon variant has **not** been installed on hardware.
- **Data checks:** A read-only hardware export matched all ten saved user Archive variables and four installed App payloads after installation.

## 📦 Installation

There is no release or universal installer. The physical installation and its safeguards are recorded in [hardware observations](docs/HARDWARE.md). Generated staged candidates are tied to a specific Archive layout; keep them in the emulator until that layout and available space are checked on the device.

## 🚀 Quick start

Build the minimal Python loader with Python 3 and the Arm GNU Toolchain on `PATH`:

```powershell
python tools/build.py payload/answer.c --output deliver/NATIVE.py
```

For emulator research, provide your own OS bundle at `info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2` and use the sibling `../ti84evo-emu` checkout. Run a read-only firmware audit first:

```powershell
python tools/audit_launcher_registry.py
```

## 🎨 Custom icons

`tools/build_segmented_app_installer.py` accepts `--icon-png <64x64.png>` for source-built Apps. Install Pillow to read PNGs (`python -m pip install Pillow`). An original example is available through `--example-custom-icon`.

The tested synthetic twelve-record emulator layout used:

```powershell
python tools/build_segmented_app_installer.py --layout "ARCHIVE 42 0 12 16529216" --stacked-original-with-smartpad --holder-size 4096 --chunk-size 1024 --example-custom-icon --output-dir .build/custom-icon-candidate
python tools/probe_stacked_original_app.py .build/custom-icon-candidate/manifest.json <smartpad_reinstall_evidence_dir>
```

The probe compares every displayed icon pixel with the Archive asset before and after two guest RAM resets. Its input layout is a synthetic fixture, **not** a current physical-calculator diagnostic. The owner’s calculator now has a different Archive layout; do not transfer this candidate to it.

## 🔨 Building

| Part | Source |
| --- | --- |
| Native loader | `payload/answer.c`, `tools/build.py` |
| Unsigned App image | `tools/build_unsigned_app_image.py` |
| Staged Archive installer | `tools/build_segmented_app_installer.py` |
| Custom icon encoder | `tools/home_icon.py` |
| Emulator USB sender | `src/main.rs` (uses `../ti84evo-emu`) |

The EasyData relocator needs Capstone 5: `python -m pip install -r requirements-relocation.txt`. Emulator and Rust build commands, including the full validator list, remain in the [detailed reference](docs/REFERENCE.md).

## 📚 Documentation

- [Exploit path and layout checks](docs/EXPLOIT.md)
- [Hardware observations and data preservation](docs/HARDWARE.md)
- [Research results and limits](docs/RESEARCH.md)
- [Detailed research reference and validator commands](docs/REFERENCE.md)

The earlier app shells and FlowEVO port remain in Git history at `archive/pre-exploit-only-2026-12-26`.

## 📄 License

No license is published in this repository. Texas Instruments and TI-84 are trademarks of Texas Instruments; this research is not affiliated with or approved by TI.
