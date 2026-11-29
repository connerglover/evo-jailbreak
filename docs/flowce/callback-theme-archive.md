---
title: Callback theme saves and fresh-boot recovery
sidebar_position: 33
---

# Callback theme saves and fresh-boot recovery

The full FlowEVO callback image saves its theme through the original More →
Themes menu on the TI-84 Evo OS 7.1.0.4421 emulator. This trial checks two
saved generations, a fresh guest boot followed by **manual scanner
reinstall**, and fallback when the newer Archive record fails its CRC. It
does not demonstrate an automatic boot hook or a physical full-image launch.

## Reproduce

Build the owned callback image and run its
[base validator](owned-callback-fiber-trial.md). From the repository root:

```powershell
python demo/flowce/validate_callback_theme_archive.py <evidence_dir>
python demo/flowce/package_callback_trial.py <evidence_dir>
```

The validator starts with the same installed splash state used by the base
callback replay. It presses `5`, opens More → Themes, selects NIGHT (`2`),
then reopens Themes and selects PAPER (`3`). It reads the native theme index,
theme bytes, save counters, CRC-valid Archive records, and editor background
pixels. Quit must restore SmartPad and release the OS allocation.

For recovery, the validator copies the saved guest flash and starts a new
guest boot. It sends `XIPSCAN.py` through guest USB, runs the installer, and
opens SmartPad. It repeats this with one byte of the newer theme record
deliberately changed in a separate flash copy.

## Checked results

| Stage | Native theme | Archive generation | Editor background RGB |
| --- | --- | --- | --- |
| NIGHT saved | 1 | 1 | `8, 8, 16` |
| PAPER saved | 2 | 2 | `247, 231, 173` |
| Fresh boot and scanner reinstall | 2 | 2 | `247, 231, 173` |
| Newer record damaged, then reinstall | 1 | 1 | `8, 8, 16` |

![PAPER theme in the callback build](evidence/flowevo-callback-theme-paper.png)

![NIGHT recovered from the older Archive record](evidence/flowevo-callback-theme-fallback.png)

The two theme records held `1\0` and `2\0`, with generations 1 and 2.
Fresh boot read generation 2 once without saving a new record. After the
CRC damage, only generation 1 remained valid and was loaded once. The native
XIP image bytes were unchanged in each stage. All guest stages reported zero
resets. The [compact result](../../demo/flowce/evidence/flowevo-callback-theme.json)
records counters, bytes, pixels, and screenshot hashes.

## Evidence boundary

Conner reported that a longer loading-screen power-off removed the old
SmartPad hook and NIGHT theme, while older Archive modules remained on the
calculator. This emulator trial supports recovering a saved theme **after
explicit reinstall**. It does not establish that the full callback image can
reach the editor safely on hardware, that the theme is automatically restored
on boot, or that physical Archive compaction and corruption behave like this
emulator copy.
