---
title: FlowEVO main-loop link audit
sidebar_position: 19
---

# FlowEVO main-loop link audit

The standard FlowCE `main1()` object now participates in an ARM link attempt
with all 22 top-level C++ units, pinned Giac/uSTL/tommath objects, and the
upstream font/palette C units. The image does **not** link yet: 39 unique
platform or runtime symbols remain unresolved. This is a more specific gate
than the [22-unit compile audit](startup-storage-seams.md), not guest execution
of `main1()`.

## Reproduce

```powershell
python demo/flowce/link_phase3.py --compile-all
python demo/flowce/probe_main_link.py
python demo/flowce/probe_phase3_guest.py --main-display
```

The link audit intentionally exits zero after writing its diagnostic report.
Its `linked` field is `false`, and the exact linker output and missing symbol
list are under `.build/flowce/main-link/`. The probe includes **196 objects**.
The `--main-display` command independently runs the new legacy screen adapter
inside the guest; it does not run `main1()`.

## Remaining link services

| Area | Unresolved symbols |
| --- | --- |
| Runtime and stop | `_atexit_functions`, `_fini`, `end`, `oom_hit`, `oom_reserve`, `oom_soft`, `evo_flowce_stop` |
| Keyboard and event state | `GetKey`, `GetSetupSetting`, `evo_keyboard_row`, `evo_keyboard_scan`, `getkey`, `getkey_console`, `handle_f5`, `iskeydown`, `key_discard`, `key_latch`, `key_waiting`, `lock_alpha`, `os_key_flags`, `reset_kbd` |
| Files, equations, matrices | `evo_equation_read`, `evo_equation_write`, `evo_matrix_dims`, `evo_matrix_element`, `file_exists`, `os_file_browser`, `read_file`, `write_file` |
| Clock, angle, status | `evo_battery_level`, `evo_rtc_minutes`, `get_time`, `millis`, `os_get_angle_unit`, `os_wait_1ms`, `set_time`, `statusline`, `statuslinemsg` |
| Lifecycle | `SetQuitHandler` |

The display adapter resolves ten earlier missing symbols: screen clearing,
indexed framebuffer access, pixel and rectangle drawing, two legacy font
calls, palette color conversion, clipping state, and frame presentation.
It uses the pinned FlowCE indexed framebuffer and font routines with an Evo
RGB565 presentation pass. The guest validation linked **1,344,152 bytes** at
`0x00eb7d38`, traced `os_fill_rect`, `os_draw_string_medium`, and
`sync_screen`, checked a blue pixel at `(305,225)`, evaluated `1/2` with
native Giac, and restored the original SmartPad slot. Evidence is in ignored
`.build/flowce/giac-guest-9afwphfm/`.

The adapter uses current FlowCE fonts for legacy CE text calls, so its
metrics and appearance are not yet a pixel-identical replacement for CE OS
fonts. The framebuffer, heap, and Archive addresses are emulator trial
locations. The remaining services need real implementations and `main1()`
must be linked, launched, and tested before this is an integrated app. Do
not transfer the diagnostic image to physical hardware.
