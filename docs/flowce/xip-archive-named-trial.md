---
title: Named FlowEVO Archive files trial
sidebar_position: 38
---

# Named FlowEVO Archive files trial

The upstream FlowCE File menu uses `write_file`, `read_file`, and
`os_file_browser` for named sessions. This **emulator-only** trial connects
those calls to Evo Archive storage. The guest can select **Save session as**,
save a second version under the same name, list multiple names, and reopen
one through **Load session** after a fresh boot. The existing default
`session.xw` and `FocusUI` records continue to use their own Archive
families.

Each named file gets a numeric ID and two `FEFnnns` module slots, where
`nnn` is the ID and `s` is the generation slot. The record contains the
original filename, data, generation, and CRC. The File menu enumerates
valid records by filename and chooses the newest valid generation per ID.
If the newest copy is damaged, the older CRC-valid copy remains readable.
The module name is an internal carrier; users see the original filename.

The recorded image is **2,023,172 bytes** and requests **330,980 bytes**
from the OS allocator. It was linked at `0x00ee2f60` and archived at
`0x00e120c0` in the emulator. The 332-byte guest scanner found that image
without a literal Archive address.

## Reproduce

Complete the common build prerequisites in the [scanner trial](xip-scanner-trial.md#reproduce-in-the-emulator).
From the repository root:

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
python demo/flowce/validate_xip_archive_theme.py $run
python demo/flowce/validate_xip_archive_session.py $run
python demo/flowce/validate_xip_archive_named.py $run
```

Run the named validator last: its Quit replay writes `quit-home.flash`,
which the session validator uses for a different starting history. Every
step sends the installer through the guest Python route and drives the
calculator's native UI. Flash files, states, screenshots, and traces remain
in the ignored `$run` directory. The [named-file validator](../../demo/flowce/validate_xip_archive_named.py)
independently parses Archive metadata and CRCs, then reads the active
filename, history, service counters, and allocation state from guest RAM.

## Observed result

The guest saved `1.xw` with six history rows, evaluated one more `1+1`,
then saved an eight-row generation 2. It also saved `2.xw` under a distinct
ID. The File menu displayed `session.xw`, `1.xw`, and `2.xw`:

![FlowEVO File menu listing three sessions](evidence/flowevo-xip-archive-named-browser.png)

After fresh emulator boots, the guest loaded the newest `1.xw` and the
separate `2.xw` through that menu. Corrupting generation 2 of `1.xw` in a
**copy** of flash caused the guest to load its older six-row generation 1.
Normal Quit kept both names, wrote the next version of the active file,
released the OS allocation, and restored usual SmartPad. The executable
image remained byte-for-byte unchanged through the file writes and fresh
boots. The [checked record](../../demo/flowce/evidence/flowevo-xip-archive-named.json)
contains the exact rows, file IDs, generations, counters, and reload results.

A later 200 KB-heap image also exercised **loss of both** `1.xw` generations.
The validator flipped one data byte in each record in a copied flash image,
confirmed that both CRCs failed, then started a fresh guest and reinstalled
FlowEVO. The File browser showed only the unaffected `session.xw` entry;
it did not read either damaged `1.xw` copy and recorded zero guest resets.
The [screen](evidence/flowevo-xip-archive-all-corrupt.png) and
[checked record](../../demo/flowce/evidence/flowevo-xip-archive-all-corrupt.json)
are from that later image. This checks omission of unreadable copies, not
recovery of their contents.

## Limits and next porting work

The current adapter accepts printable ASCII filenames up to 32 bytes and
allocates saved-file IDs monotonically from 0 to 899; IDs 900–999 are reserved
for [downloaded script carriers](xip-archive-script-trial.md). The upstream File browser accepts
at most 31 entries in one list. The tested route here is named `.xw` sessions;
the published steps build excludes the script editor, while the separate
script trial exercises its Run script path. File deletion, ID reuse, more than
31 listed files, storage pressure, interrupted writes, and long-term
garbage collection are open. The firmware service addresses and 4 MiB
Archive scan window remain experimental.

The owner's physical calculator has passed a bounded [330,888-byte OS
allocation](hardware-owned-arena-330k-probe.md). This image requests **92 bytes more** than that test
and has not been transferred to hardware. Named Archive persistence after
a physical loading-screen boot remains unproven. This is progress on
FlowEVO's real File menu, not a complete 1:1 file or app port.
