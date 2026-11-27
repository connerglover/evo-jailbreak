---
title: Evo OS handle arena audit
sidebar_position: 25
---

# Evo OS handle arena audit

FlowEVO's current diagnostic executes its 1,767,816-byte `.text` from a
fixed Archive address. Its 5,308-byte `.data` and 44,060-byte `.bss`, heap,
indexed framebuffer, and callback stack use fixed SRAM ranges that the OS
has not granted. The next loader needs an owned RAM strategy for those
mutable regions and a safe way to run code from Archive.

## Firmware path

In the pinned 7.1.0.4421 firmware bundle, the nonsecure OS image contains a
wrapper at `0x00451020`. It forwards an allocation category and byte count
to `0x00387444`, which uses a descriptor at `0x2009b214`. Its normal return
is a **handle**: the first word of that handle points to the data block.
The descriptor includes an arena data boundary and end, so a single
request can fail without modifying the descriptor. The addresses and call
shape are firmware-specific observations, not a published SDK contract.

## Reproduce the emulator measurement

Build the [full-double main diagnostic](full-double-integration.md) with
the Archive file trial enabled so it saves the matching Home state and
flash. Then pass its printed evidence directory to the probe:

```powershell
$env:EVO_MAIN_ARCHIVE_FILE_TRIAL = '1'
$env:EVO_MAIN_RAM_FILE_TRIAL = '1'
$env:EVO_MAIN_RAM_RESTORE_TRIAL = '1'
python demo/flowce/probe_phase3.py --scope all --jobs 4
python demo/flowce/probe_phase3_guest.py --main-direct
Remove-Item Env:EVO_MAIN_ARCHIVE_FILE_TRIAL
Remove-Item Env:EVO_MAIN_RAM_FILE_TRIAL
Remove-Item Env:EVO_MAIN_RAM_RESTORE_TRIAL
python demo/flowce/probe_os_arena.py .build/flowce/giac-guest-<run-id>
```

The probe copies the saved flash for **each** request, then uses GDB to
call the firmware wrapper in the saved Home state. It waits for the
original program counter before reading the return register, descriptor,
and handle. It leaves the source state and flash untouched. The resulting
`os-arena-summary.json` and GDB transcripts stay in the ignored run
directory. This is a debugger intervention, not a guest-facing installer.

The committed [result](../../demo/flowce/evidence/flowevo-os-arena.json)
from `.build/flowce/giac-guest-0yd8sn8o` is:

| Category 1 request | Result | Data boundary afterward |
| ---: | --- | --- |
| 64 bytes | handle `0x2017d124`, data at `0x20121aec` | `0x20121b2c` |
| 262,144 bytes | same handle and data start in a fresh state | `0x20161aec` |
| 1,773,132 bytes (current complete binary) | null handle | unchanged at `0x20121ae4` |

The descriptor's end was `0x2017cc84` in all three fresh trials. The
whole diagnostic image cannot be copied into this arena in that Home
state. That does **not** rule out an Archive XIP loader: its mutable
sections plus measured heap, framebuffer, and stack needs are much smaller
than the code image. The 256 KiB result shows capacity for one request at
that instant, not a reservation across Python exit, SmartPad launch,
compaction, pressure, sleep, or power cycles.

The handle's indirection means FlowEVO cannot hold the data pointer as an
unmanaged permanent address without proving the OS's pinning and lifetime
rules. This probe does not establish a release function, a lock operation,
memory permissions, maximum sustained allocation, or a hardware ABI. No
physical calculator test has called this allocator. The existing fixed
SRAM image remains an emulator diagnostic and must not be installed on
hardware as a full port.
