---
title: Callback clock-setting trial
sidebar_position: 64
---

# Callback clock-setting trial

The original FlowCE Config → Set time menu now reaches the opt-in Evo RTC
setter from the full SmartPad callback image. This uses the same
OS 7.1.0.4421 nonsecure `TIME` word at `0x40102044` as the earlier
[direct-input trial](xip-rtc-set-trial.md). It is a private register adapter,
not a verified public OS time service.

## Reproduce

From the repository root, with the supplied firmware, Arm GNU Toolchain,
Python, and sibling `ti84evo-emu` checkout:

```powershell
$env:EVO_MAIN_PIC_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_DATA_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_WORK_TRIAL='1'
$env:EVO_MAIN_XIP_RELOC_TRIAL='1'
$env:EVO_MAIN_XIP_SCAN_TRIAL='1'
$env:EVO_MAIN_HEAP_BYTES_TRIAL='200000'
$env:EVO_MAIN_RAM_FILE_TRIAL='1'
$env:EVO_MAIN_ARCHIVE_FILE_TRIAL='1'
$env:EVO_MAIN_ON_TRIAL='1'
$env:EVO_MAIN_RTC_SET_TRIAL='1'
python demo/flowce/probe_phase3_guest.py --main-fiber
python demo/flowce/validate_callback_owned_fiber.py <evidence_dir>
python demo/flowce/validate_callback_on_cancel.py <evidence_dir>
python demo/flowce/validate_callback_rtc_set.py <evidence_dir>
```

The validator opens the original More → File → Config → Set time route with
guest keys. It enters `12.5`, traces native `set_time()` and its RTC register
write, checks the native call counter and before/after words, then reopens the
prompt. It also enters invalid hour `24`, checks that the setter was not
called again and the readback stayed the same, then quits and reopens usual
SmartPad. Because this build also enables the ON trial, it checks that Quit
restored the original ON callback.

The checked image SHA-256 is
`d8ea86b608fe2a94d81c69d4f10ea032b5ce8a1459d28ccbc274467def6e1324`.
The [result](../../demo/flowce/evidence/flowevo-callback-rtc-set.json)
records one native call at `0x00f97400`. The
[instruction trace](../../demo/flowce/evidence/flowevo-callback-rtc-set-trace.log)
contains the `str r0, [r2, #68]` write. The native before/after words were
`0x0000001e` and `0x0000cc9e`: 00:00:**30** became 12:50:**30**. The
[reopened prompt](evidence/flowevo-callback-rtc-readback.png) displayed
`12.5`. The invalid `24` input left that readback unchanged. Normal Quit
restored SmartPad and the firmware ON callback `0x0015f121`, released its OS
allocation, and caused zero guest resets.

![FlowEVO clock prompt displaying the checked 12.5 readback](evidence/flowevo-callback-rtc-readback.png)

## Evidence boundary

The firmware identifies this RTC register and bit layout; the guest emulator
models the write and readback. No physical calculator has run this full
callback image or checked the private RTC write. The adapter reads and writes
the time word without a lock, so a concurrent second tick could alter the
preserved seconds. The physical OS clock, date, standby, and long power-off
behavior remain untested. The existing `deliver/FLOWCB` package is a
different image and does not include this opt-in setter.
