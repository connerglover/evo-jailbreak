# Home icons

## File format

For OS 7.1.0.4421, a Home icon is 64 × 64 pixels. The tested asset starts
with five little-endian 16-bit values: `2, 64, 64, 0, palette_count`. It then
stores up to 256 RGB565 palette entries and run-length encoded palette indices.
`tools/home_icon.py` converts a 64 × 64 PNG and checks the decoded result.

```powershell
python tools/home_icon.py --png icon.png --output icon.bin
python tools/validate_home_icon_format.py
```

The converter rejects other sizes and images with more than 256 colors after
RGB565 conversion. Keep a copy of the PNG: the binary format is tied to the
tested OS, and the current installer is tied to a particular Archive layout.

## A native-looking design

The stock Home icons seen on the tested OS use a simple centered symbol, a
small color palette, and generous space around the edges. To make original
art that fits that grid:

1. Create a 64 × 64 RGB PNG. Keep the main shape inside roughly the central
   48 × 48 pixels, with an uncluttered border around it.
2. Use one recognizable silhouette, a pale tile or dark contrasting field,
   and a few flat colors. Keep important strokes at least two pixels wide.
3. Make two copies with identical pixels except for one accent color. Use a
   brighter accent for the selected icon and a quieter one for idle. Keep the
   top-left corner color identical in both files.
4. Inspect the pair, then view each PNG at 64 × 64 and on a 320 × 240 mock
   Home screen. The RGB565 conversion can merge colors that looked distinct
   in the editor.

Use your own artwork rather than copying a TI App icon. These are visual
guidelines from the tested Home grid, not a rule enforced by the OS.

The EvoColor example uses a dark navy tile, a cyan diamond, and a yellow
center. Its PNG-equivalent colors are RGB565 `0x182d`, `0x07ff`, and
`0xffe0`. The source is `example_icon()` in `tools/home_icon.py`.

Generate editable selected and idle PNGs for that example, then validate the
pair before building an App record:

```powershell
python tools/home_icon.py --example-pair .build/icon-art
python tools/home_icon.py --inspect-pair .build/icon-art/selected.png .build/icon-art/idle.png
```

The example has 1,080 accent pixels. `--inspect-pair` rejects a changed shape,
more than one color change, a changed corner, or colors that merge when mapped
to RGB565. Edit both PNGs together and run the inspection again after each
change. `--png selected.png --output selected.bin` can also encode one asset
without building a flash image.

## Selected and idle states

Home calls the icon provider when it builds the fifth row. Moving focus
between tiles does not call the provider again. The revised GCBOOT emulator
candidate copies the icon asset to RAM, switches its accent palette entry with
focus, and recolors Home's landscape drawing buffer. Home repeatedly copies
that buffer to the display, so recoloring only displayed pixels caused the
physical idle icon to flicker:

| Focus | Outer diamond | Center |
| --- | --- | --- |
| Selected | Cyan `0x07ff` | Yellow `0xffe0` |
| Idle | Muted blue `0x035a` | Yellow `0xffe0` |

The routine checks Home's 17-item grid and the icon's unchanged corner before
editing its drawing buffer. It leaves other colors alone. A selected and idle
PNG pair can configure that corner and one accent-color swap:

```powershell
python tools/build_gc_boot_record.py --runner --selected-icon-png selected.png --idle-icon-png idle.png --output-dir .build/my-gcboot
```

Both PNGs must be 64 × 64, use no more than 256 RGB565 colors, keep the same
shape, and differ by one accent color. The converter rejects pairs that merge
colors, change the corner, or use multiple color changes. The selected PNG
must also match the icon already installed in the App holder; this command
only builds GCBOOT record bytes and does not install either icon or flash them.
A fresh staged installer and layout validation are required for a new pair.

`python tools/validate_gc_hover_pair.py <installed-flash>` checks a second
green/magenta pair on host-patched synthetic flash. The default cyan/blue
pair is covered by `validate_gc_hover_icon.py`, including selected, idle,
selected-again, and App screens. On the current hardware GCFIXB build, 13
post-GarbageCollect idle screenshots over about 17 seconds and six more after
changing focus matched pixel for pixel; selected and idle differed in 1,080
pixels. That sampling did not reproduce the earlier reported flicker. See
`docs/USB_CONTROL.md`. Arbitrary shape changes still need a different Home
redraw approach.

Future builds now recolor the landscape buffer on every Home draw. The older
routine scanned it on every sixteenth draw, which could leave a stale accent
between redraws. A host-patched v5 emulator trial sampled the idle blue accent
from 1 through 500 ms after moving focus, with no reset or Archive write.
The same trial cold-booted, opened the Apps list, ran GarbageCollect, and
opened the Apps list again (`tools/validate_hover_eager.py`, ignored
`.build/hover-eager-86oqq5mm/` and `.build/resident-gc-final-gc-6l5q7rrd/`).
The green/magenta custom pair also passed selected, idle, reselected, and
App-screen checks with the new default (`.build/gc-hover-pair-q_u7gcut/`).
The physical video does not establish that this revised code removes flicker
on the calculator; the current installed hook still uses its older bytes.

## Installation boundary

The [two-carrier EVIC/1 guest build](EVOP_HOME18_EVIC_GUEST.md) converts two
archived, CRC-checked icon pairs into separate Home art and titles. Its selected
and idle pixels matched both assets before and after GarbageCollect, Reset RAM,
and cold boot in the emulator. The conversion is part of building the guest
boot record: changing an EVIC variable alone does not update a Home tile, and
this build has not been installed on a calculator.

`tools/build_segmented_app_installer.py --icon-png icon.png` builds a custom
icon for its supported synthetic layouts. The current calculator has a
separately installed icon. A new PNG requires a newly validated staged
Archive installation; copying `icon.bin` through WebTILP alone does not
replace the Home icon.
