---
title: OS-owned FlowEVO Archive session trial
sidebar_position: 36
---

# OS-owned FlowEVO Archive session trial

This **emulator-only** trial combines the guest-side [Archive scanner](xip-scanner-trial.md),
relocated native FlowEVO image, OS-allocated RAM, and the [two-slot session
adapter](session-archive-transport.md). The native FlowEVO main loop runs
from the calculator's Archive. Its upstream `session.xw` saves go through
firmware Archive create, write, and delete services. A new guest boot runs
the small Python installer, scans for the image again, and loads the saved
session. No host process injects the session into RAM.

The combined image is **2,020,576 bytes** and requests **330,888 bytes**
from the OS category 0 allocator for mutable data, framebuffer, heap, and
stack. The scanner is **332 native bytes**. The image was linked at
`0x00ee2f60`, stored at `0x00e12ae0`, and executed with a flash relocation
of `-853,120` bytes. The [RAM audit](../../demo/flowce/validate_pic_owned_data.py)
compared 77,080 initialized bytes and 12,102 relocation records with the
guest state. It also checked that the active console history and framebuffer
pointed inside the OS allocation.

## Reproduce

Use the pinned OS 7.1.0.4421 bundle, Python, Arm GNU Toolchain, WSL PIC
Newlib build, and sibling `ti84evo-emu` checkout. Complete the common build
steps in the [scanner trial](xip-scanner-trial.md#reproduce-in-the-emulator),
then run from the repository root:

```powershell
$env:EVO_MAIN_PIC_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_DATA_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_WORK_TRIAL='1'
$env:EVO_MAIN_XIP_RELOC_TRIAL='1'
$env:EVO_MAIN_XIP_SCAN_TRIAL='1'
$env:EVO_MAIN_RAM_FILE_TRIAL='1'
$env:EVO_MAIN_ARCHIVE_FILE_TRIAL='1'
python demo/flowce/probe_phase3_guest.py --main-direct
$run='.build/flowce/giac-guest-<run-id>' # use the directory printed above
python demo/flowce/validate_pic_owned_data.py $run
python demo/flowce/probe_main_quit.py $run `
  --start-flash "$run/main-direct-third.flash" `
  --start-state "$run/main-direct-third.state"
python demo/flowce/validate_xip_archive_session.py $run
```

The validator checks the image bytes after each save, the live native save
and load counters, both CRC-valid slots, exact session bytes in guest RAM,
and restored history after fresh boots. It also corrupts the newest record
in a **copy** of the emulator flash and checks that a new guest loads the
older slot. The normal Quit probe traces firmware memory release, verifies
the category 0 slot and handle count return to baseline, and reopens the
usual SmartPad screen. Run logs, screenshots, states, and flash copies stay
under the ignored `$run` directory.

## Observed result

The first three calculations created generations 1, 2, and 3 with **zero
native save failures**. A fresh boot loaded generation 3 exactly. At that
point the last displayed result, `10`, had not yet reached the saved
record. Normal Quit wrote generation 4 containing `10`; another fresh boot
restored it. The saved history also contains the `kill` command used by the
upstream Quit path. After generation 3 was deliberately damaged, a fresh
boot loaded valid generation 2. The executable image remained byte-for-byte
unchanged during these writes and reloads. The [checked record](../../demo/flowce/evidence/flowevo-xip-archive-session.json)
contains the save counts, slot generations, RAM session hashes, and restored
rows.

## Evidence boundary

The owner's physical OS 7.1.0.4421 calculator passed the separate
[306,196-byte allocation test](hardware-owned-arena-306k-probe.md), including
release and restoration of usual SmartPad. The combined image requests
**24,692 more bytes**. It has not been transferred to or executed on that
calculator. The emulator shows that this firmware's Archive service paths
and OS allocator can support the combined flow under the tested conditions;
it does not prove physical Archive free space, long-run handle stability,
flash write behavior under power loss or pressure, or recovery after the
calculator's loading-screen cold boot. The two-slot format and direct
firmware addresses remain experimental. The image retains placeholder
platform services and disabled Giac functions, so it is not a 1:1 release.
The matching [330,888-byte bounded hardware test](hardware-owned-arena-330k-probe.md)
is packaged separately.
