---
title: FlowEVO main-loop link audit
sidebar_position: 19
---

# FlowEVO main-loop link audit

The standard FlowCE `main1()` object now participates in an ARM link attempt
with all 22 top-level C++ units, pinned Giac/uSTL/tommath objects, and the
upstream font/palette C units. The production image does **not** link yet: 30
unique platform or runtime symbols remain unresolved. A separate
[diagnostic image](main-startup-diagnostic.md) supplies placeholders for those
services and has executed `main1()` in the emulator. That diagnostic link is
not a completed service implementation.

## Reproduce

```powershell
python demo/flowce/link_phase3.py --compile-all
python demo/flowce/probe_main_link.py
python demo/flowce/probe_phase3_guest.py --main-display
python demo/flowce/probe_phase3_guest.py --ce-input
```

The link audit intentionally exits zero after writing its diagnostic report.
Its `linked` field is `false`, and the exact linker output and missing symbol
list are under `.build/flowce/main-link/`. The probe includes **201 objects**.
The `--main-display` command independently runs the new legacy screen adapter
inside the guest. The `--ce-input` command tests the
[keyboard bridge](keyboard-adapter.md). Neither runs `main1()`.

## Remaining link services

| Area | Unresolved symbols |
| --- | --- |
| Runtime and stop | `_atexit_functions`, `_fini`, `end`, `oom_hit`, `oom_reserve`, `oom_soft`, `evo_flowce_stop` |
| Keyboard and event state | `GetSetupSetting`, `evo_keyboard_row`, `evo_keyboard_scan`, `handle_f5`, `iskeydown`, `lock_alpha`, `os_key_flags`, `reset_kbd` |
| Files, equations, matrices | `evo_equation_read`, `evo_equation_write`, `evo_matrix_dims`, `evo_matrix_element`, `file_exists`, `os_file_browser`, `read_file`, `write_file` |
| Clock, angle, status | `evo_battery_level`, `os_get_angle_unit`, `os_wait_1ms`, `set_time`, `statusline`, `statuslinemsg` |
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

The keyboard adapter resolves six old symbols but introduces the explicit
`evo_input_yield` scheduler hook, a net reduction of five missing symbols.
The [shared fiber service](main-fiber.md) now supplies that hook and has
resumed `GetKey()` across SmartPad callbacks. The diagnostic image now launches
`main1()` on that scheduler, but its first-key lifecycle fails.

The [clock adapter](clock-adapter.md) supplies `get_time`, `millis`, and the
RTC minute/hour readers from guest-visible registers. It resolves three more
missing symbols. Clock setting, angle mode, battery state, and waits are still
separate platform services.

The adapter uses current FlowCE fonts for legacy CE text calls, so its
metrics and appearance are not yet a pixel-identical replacement for CE OS
fonts. The framebuffer, heap, and Archive addresses are emulator trial
locations. The remaining services need real implementations and `main1()`
must survive several keys before this is an integrated app. Do not transfer
the diagnostic image to physical hardware.
