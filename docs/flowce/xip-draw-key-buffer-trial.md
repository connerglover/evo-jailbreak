---
title: Keys pressed during menu drawing
sidebar_position: 47
---

# Keys pressed during menu drawing

Pinned FlowCE calls `key_latch()` and `key_waiting()` while it paints menus,
graphs, and other long frames, so a key pressed during drawing can be read
by the next `getkey()`. The direct Evo adapter previously left these calls
disconnected from its matrix reader. Its direct mode now puts newly observed
key codes into the existing eight-entry queue. It remembers the last raw
key code, not just a pressed flag, because the drawing path can miss the
brief release between two different keys.

## Guest replay

The [validator](../../demo/flowce/validate_xip_draw_key_buffer.py) starts
at the original FlowCE editor after three calculations. It presses Y= for
one emulated millisecond, releases it, then holds Down for 50 ms while the
Algebra card is drawing:

```text
+yequ wait=1 -yequ +down wait=50 -down wait=300
```

The image before this change returned F1 only: no draw-time capture, 18
total native key returns, and the menu kept its first item selected.
The new image recorded one capture, returned Down as the 19th key, and
selected the second item. The guest write watch stopped at `0x00e77b0a`
inside native `key_latch()` as its capture counter became one; the
[watch log](../../demo/flowce/evidence/flowevo-draw-key-buffer-watch.log)
records that stop. Both runs
reported zero guest resets. The [checked comparison](../../demo/flowce/evidence/flowevo-draw-key-buffer.json)
includes the two image and screen hashes.

![Earlier image with the first Algebra item selected](evidence/flowevo-key-buffer-old.png)

![Buffered image with the second Algebra item selected](evidence/flowevo-key-buffer-new.png)

## Reproduce

Build the direct, OS-owned XIP image with the flags in the
[RTC trial](xip-rtc-set-trial.md#reproduce), then run:

```powershell
python demo/flowce/validate_pic_owned_data.py .build/flowce/giac-guest-<new-run-id>
python demo/flowce/validate_xip_draw_key_buffer.py .build/flowce/giac-guest-<new-run-id>
```

To repeat the before/after comparison, use the same flags to build a
diagnostic control image with
`$env:EVO_MAIN_BOOL_LATCH_CONTROL_TRIAL='1'`. Save its printed run directory
as `$control`, run
`Remove-Item Env:EVO_MAIN_BOOL_LATCH_CONTROL_TRIAL`, and build the normal image
as `$new`. Then run:

```powershell
python demo/flowce/validate_xip_draw_key_buffer.py $new --control-run $control
```

The switch restores the earlier boolean latch only for this comparison;
`startup-summary.json` records which image used it.
The new image was 2,026,256 bytes, archived at `0x00e114b0`, and requested
431,128 bytes of OS-owned RAM. Its 15-stage startup, math, menu, graph, and
owned-memory checks passed. The seven function/editor chords, all 31 Alpha
legends, the idle wait, and ordinary Quit also passed on that image.

This is an emulator timing test. It proves this particular guest key press
reached native `key_latch()` and changed the original menu selection. A
repeat of the **same** physical key can still be missed if no matrix read
observes its release. Queue capacity is eight; a ninth pending press is
counted as dropped. Direct matrix polling, and especially the full image's
first key after the splash, remain unverified on hardware; earlier hardware
variants reset RAM there.
