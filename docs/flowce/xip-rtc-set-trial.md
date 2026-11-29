---
title: FlowEVO clock-setting trial
sidebar_position: 60
---

# FlowEVO clock-setting trial

The pinned standard FlowCE v2.4 Config menu calls `set_time(h, m)` after its
**Set time** prompt. FlowEVO could already read the Evo RTC for its clock,
but its setter was a placeholder. This opt-in trial connects that original
menu action to the OS 7.1.0.4421 nonsecure RTC `TIME` word at `0x40102044`.
The firmware's RTC path identifies seconds in bits 0–5, minutes in 6–11,
and hours in 12–16. The adapter bounds hours to 0–23 and minutes to 0–59,
copies the seconds read immediately before the write and preserves all
unrelated bits, then writes the new
hour and minute fields. It is **not** a verified public Evo OS time API.

## Emulator result

The [guest replay](../../demo/flowce/validate_xip_rtc_set.py) entered the
original **More → File → Config → Set time** route and typed `12.5`.
The [native trace](../../demo/flowce/evidence/flowevo-xip-rtc-set-trace.log)
entered `set_time` at `0x00f9720c` and executed the register write. The
native before/after words were `0x00000028` and `0x0000cca8`: 00:00:**40**
became 12:50:**40**. Reopening the prompt displayed
[12.5](evidence/flowevo-xip-rtc-readback.png). Entering an invalid hour of
`24` did not call the setter or change that readback. The replay counted zero
guest resets. After setting the time, normal Quit restored the original
SmartPad callback and its usual screen. The independent
[OS-owned-memory check](../../demo/flowce/evidence/flowevo-xip-rtc-owned.json)
compared 77,200 initialized bytes and 12,133 relocation records for this
image. Its [checked record](../../demo/flowce/evidence/flowevo-xip-rtc-set.json)
pins the image hash, native address, words, and screen hash.

A separate replay typed `12.34` and read back
[12.33](evidence/flowevo-xip-rtc-fractional.png). The pinned `console.cc`
computes minutes with `m = 100 * (d - h)` and truncates the floating-point
result to an integer; the guest's result follows that source path. The
published CE UI has not been run for this case, so this is **not** a claim
that a physical CE displays the same value. The adapter itself receives
integer hours and minutes and does not introduce that truncation.

## Reproduce

Complete the ARM/PIC/Newlib prerequisites in the
[XIP scanner trial](xip-scanner-trial.md), then run from the repository root:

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
python demo/flowce/validate_xip_rtc_set.py $run
```

Replace the placeholder run ID with the path printed by the build. The
validator checks the exact Archive image, drives menu and prompt keys,
traces native `set_time`, inspects its OS-owned RAM counters and RTC words,
checks the reviewed readback pixels, tests normal Quit and SmartPad
restoration, and checks every guest stage for a reset.
Its disposable flash, states, screenshots and full logs remain under `$run`.

## Boundary

The sibling emulator models RTC writes as resetting its time-of-day count;
its RTC register map remains a first-cut model. The supplied firmware
identifies the register and field layout, but no physical clock-setting
test has been run, and the adapter calls no documented OS service. A
hardware trial would also need to check the OS clock and date after leaving
FlowEVO, standby, and a loading-screen boot. This diagnostic is not included
in the hardware FLOWIRQ package. The full 1:1 port remains open.
The read/modify/write sequence can also race an RTC second tick; a verified
firmware setter would be preferable before treating this as a release API.

The [full callback trial](callback-rtc-set.md) separately reaches the same
setter through SmartPad events, checks the OS readback, and restores SmartPad
and the ON callback on Quit in the emulator.
