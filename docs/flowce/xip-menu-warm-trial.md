---
title: Idle menu preparation trial
sidebar_position: 48
---

# Idle menu preparation trial

The pinned standard FlowCE v2.4 input loop calls `focus_warm()` about every
320 ms while the console waits for a key. It lays out the next fixed menu's
math previews before that menu opens. The Evo direct-keypad loop previously
omitted that call. FlowCE also gates it on a private CE allocator query,
`malloc(0xffffff)`, which Newlib does not provide. This trial restores the
idle call and replaces only that query in the disposable ARM source overlay
with `evo_heap_free_bytes()`.

The Evo query counts the unallocated portion of the OS-owned Newlib heap. It
does not count reusable blocks already freed inside Newlib. It can therefore
decline optional preparation early, but it cannot claim more unallocated
space than `_sbrk` can grant. A weak zero-return implementation keeps the
smaller UI probes linkable; the full-image runtime supplies the real bound.

## Emulator evidence

The [guest validator](../../demo/flowce/validate_xip_menu_warm.py) compared
the rebuilt image with the prior same-configuration image after the same
three calculator calculations, before opening a menu. The [record](../../demo/flowce/evidence/flowevo-menu-warm.json)
shows all seven upstream `KP` preview pointers populated in the new image,
versus zero in the older image. Over a further 2.5-second guest console wait,
the native adapter's warm-call count rose from 21 to 31. Its returned-key
count stayed at 17 and the guest requested zero resets. These checks establish
that the original preview cache was filled during the guest input path; they
do not measure physical menu latency or CE visual parity.

The new 2,026,536-byte native image had SHA-256
`64394da4f66f5ea57d97821c3faaee01e7e161712869f950356019dece013de1`.
The 15-stage guest startup/math/menu/graph and OS-owned-memory checks passed.
The draw-time key replay still captured Down during the Algebra card and
reported zero resets. Seven modifier/chord cases passed. The 7-second idle
replay still called `focus_idle()`, accepted a later key 5, then used ordinary
Quit to restore SmartPad and release the OS allocation (695 to 694 handles).
Because cached previews use heap, the [200 KB Factor stress replay](../../demo/flowce/evidence/flowevo-menu-warm-factor99.json)
was repeated on this exact image. It completed `factor(X^99-1)`, then
normally quit and released the allocation with zero guest resets. The
original core-math menu corpus also passed on this image. These cases do not
establish a general out-of-memory recovery strategy.

## Reproduce

Use the ARM/PIC/Newlib prerequisites in the
[XIP scanner trial](xip-scanner-trial.md), then run from this repository root:

```powershell
$env:EVO_MAIN_PIC_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_DATA_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_WORK_TRIAL='1'
$env:EVO_MAIN_XIP_RELOC_TRIAL='1'
$env:EVO_MAIN_XIP_SCAN_TRIAL='1'
$env:EVO_MAIN_ON_TRIAL='1'
$env:EVO_MAIN_HEAP_BYTES_TRIAL='200000'
$env:EVO_MAIN_RAM_FILE_TRIAL='1'
$env:EVO_MAIN_ARCHIVE_FILE_TRIAL='1'
$env:EVO_MAIN_RTC_SET_TRIAL='1'
Remove-Item Env:EVO_MAIN_IRQ13_MASK_TRIAL -ErrorAction SilentlyContinue
python demo/flowce/probe_phase3_guest.py --main-direct
$run='.build/flowce/giac-guest-<printed-run-id>'
python demo/flowce/validate_pic_owned_data.py $run
python demo/flowce/validate_xip_menu_warm.py $run
python demo/flowce/validate_xip_draw_key_buffer.py $run
python demo/flowce/validate_xip_idle_status.py $run
python demo/flowce/validate_xip_factor_stress.py $run
python demo/flowce/validate_xip_core_math_parity.py $run
```

The optional `--control-run` argument accepts an earlier run made with the
same flags before idle preparation was enabled. The recorded comparison used
`.build/flowce/giac-guest-kzv7rvhc` as that local control. Run directories,
flash copies, guest states, and logs are disposable; the compact JSON record
is retained in this repository.

This remains an emulator-only input improvement. The owner-reported full
image reached the splash on physical OS 7.1.0.4421, but every first-key
variant tested so far cleared RAM. Menu warming has not been run on hardware
and does not resolve that blocker.
