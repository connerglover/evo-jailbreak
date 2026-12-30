# TI-84 Evo hardware observations

## Current v7 USB validation

On 2026-12-29 (America/Chicago), the calculator reappeared as COM4 with
`USB\\VID_0451&PID_E018`. `tools/preflight_resident_v6_usb.py --read-device`
reported product 23 and OS 7.1.0.4421. It exported the 13 visible archived
variables into ignored `.build/usb-control/v6-readonly-fh4j1fgu/device/`.
All 13 wrappers matched the pinned pre-GC baseline byte for byte, totaling
255,989 bytes; identity and directory entries remained stable before and
after export. Its `summary.json` records the per-file SHA-256 values and only
a hash of the device identity. The command used `--get-info`, `--list-files`,
and `--get-file` only. No calculator program, key press, reset, or flash writer
was used during this check.

This is a current backup of the **visible** Archive variables. The hidden
GCFIXB record, full Archive chain, and erased v7 target span were not read by
this USB command.

The owner then transferred the independent read-only `deliver/GCRES.py` and
reported a screenshot with these wrapped lines:

```text
GCHOOK 42 14 16521492 4096 0x3b3f6da3
GCSPACE 16517352 1
GCAPPS 16531896 16530316 16526176
```

The lines match the clean 14-record emulator control, including the active
GCFIXB fingerprint, the full erased 12,332-byte v7 target span, and the three
App header positions. The screenshot is saved under ignored
`.build/hardware-v7-readonly-gate/GCRES.png` (SHA-256
`9770560ac772d1d67007f1d6b98310f467211b5ba4c3a06e43cdaa0ea5e63ce6`).
This is an owner-reported physical read-only result; packaged v7 `GDNEXT`
was then transferred and run separately. It printed `GDNEXT 64`, the expected
initial stage. Its physical screenshot is saved under ignored
`.build/hardware-v7-readonly-gate/GDNEXT.png` (SHA-256
`227f6d228ffd7d4dff9c0fb16ffd2d25fde56e231106d01a275a581a9ce42adfa`).
The packaged script SHA-256 was
`ff9411e85be32e8c2d5734bcaa563d704c6cd9a1f3fad5342569a74be4b20126`.
The screenshot is an owner-reported physical result; no v7 writer had run at
that point.

The two-phase automated COM4 read-only probe then independently reproduced
both results. `tools/run_resident_v7_usb.py --probe gcres` captured the exact
three `GCHOOK`, `GCSPACE`, and `GCAPPS` lines above; after deleting only its
temporary RAM Python program, `--probe gdnext` returned `GDNEXT 64`. The
controller rechecked the device identity and exported the same 13 visible
archived variables before each phase. Its SHA-chained event journal is under
ignored `.build/usb-control/v7-hardware-probe-2026-12-29-a/v7-probe.jsonl`
with `session_bound`, `gcres_probe_ok`, and `gdnext_probe_ok` events. Both
temporary RAM Python programs were removed after their respective probes,
and the RAM Python directory was empty afterward. These checks used serial
transfer, calculator key navigation, screenshots, and Archive reads; no v7
flash writer, Reset RAM, or GarbageCollect was invoked.

The later supervised v7 stage-zero attempt stopped at the first device-info
query because Windows no longer exposed COM4 (`FileNotFoundError` opening the
port). No probe transfer or writer ran. The physical probe journal still had
only its three original events and its process lock had been released. The
stage-zero preflight must start again when USB is available.

After USB returned as COM4, the guarded four-phase stage-zero trial completed.
Fresh `GCRES` matched the active hook, all three App headers, and the full
erased v7 target; fresh `GDNEXT` returned `64`. Each temporary RAM Python
program was removed and the RAM Python directory confirmed empty before the
next phase. `GD00` then returned `NATIVE 42`, and the separate read-only
postflight returned `GDNEXT 65`. All 13 visible archived exports matched the
reviewed backup around the write. The final `GDNEXT` RAM program was removed;
no Reset RAM, GarbageCollect, or later v7 stage was run. The SHA-chained
physical journal above contains `stage_zero_gcres_ok`,
`stage_zero_preflight_ok`, `stage_zero_writer_started`,
`stage_zero_writer_result`, `stage_zero_postflight_observed`, and
`stage_zero_boundary_ok`. Its independent result screenshots have SHA-256
`1127cb02893483996832a44fd58d28419249bb8a8d0e914dc6956af0a9225945`
for fresh `GCRES`, `4c7837be33282306b18247876b9fd80abe29d8c1419f2c8289234c4e3ff5ad`
for `NATIVE 42`, and
`af974d056765e367cf07fe5ee3c7140ff42b6aeabc76ce1feaaea09e1147943d`
for `GDNEXT 65`. This establishes only the first 256-byte v7 data stage on
hardware; the remaining stages and final resident App behavior still require
separate validation.

An independent read-only audit verified all 14 journal events and six saved
screenshot hashes, exactly one `GD00` transfer/run, and seven successful
13-variable backup checks. It found no ambiguous or reset event and no
remaining stage lock.

After COM4 returned, the reviewed GD01 continuation ran in four supervised
phases. Fresh read-only `GDNEXT` returned `65`; fresh read-only `GD1SAFE`
returned `42`, confirming GD00 and an erased GD01 target. Each temporary RAM
Python program was removed and the directory confirmed empty before the next
phase. The single GD01 writer returned `NATIVE 42`; separate read-only
postflight returned `GDNEXT 66`. All 13 visible archived exports matched the
reviewed backup around the write. The final temporary `GDNEXT` program was
removed. No Reset RAM, GarbageCollect, or GD02 stage ran. The 12-event
SHA-chained journal is under ignored
`.build/usb-control/v7-hardware-probe-2026-12-29-a/v7-stage1.jsonl`; its final
hash is `e84a0299ab1c01aa8a89b6aaaa183f602fff8062387bfecea55ebb30c6494644`.
Its saved screenshots have SHA-256
`1317bc0c8c7b61db19c57395d7cd4bfe84ff2bf6bd154cf01d5114d782dd3d03`
for `GD1SAFE 42`, `acedff06c6f9685a6f18ef0b602e2d9d372248ac2538a317822126e31e2a3a45`
for `NATIVE 42`, and
`94a58cabdc6f72af53f9a40b30b9aafaf47d61d51d36c6f807b677a1e3503365`
for `GDNEXT 66`. A writer-intent file remains beside the parent journal and
prevents GD01 replay in this checkout. Later data stages remain emulator-only.

An independent read-only audit validated both physical journal hash chains,
the four GD01 screenshots and their time window, exactly one GD01 transfer
and run, the writer-intent fields, and 12 successful 13-variable backup
checks across the two staged trials. It found no ambiguous or reset event and
no stage lock. This pins the GD01 boundary for a separate GD02 trial; it does
not establish completion of GCFIXD.

The first GD02 preflight attempt stopped before transferring a calculator
program. During the required read-only re-export of all 13 visible archived
variables, `--get-file Image7` exceeded the USB client's 30-second timeout.
No `v7-GD02.jsonl` journal, GD02 writer intent, or stage lock remained, and
no `GDBK02` or GD02 program had been sent. Windows still listed COM4, but a
following read-only directory query could not configure the port and returned
`PermissionError(13, 'A device attached to the system is not functioning')`.
The calculator USB connection must recover before another preflight.

COM4 later answered read-only device info and directory queries with an empty
RAM Python directory. The reviewed GD02 preflight was retried once with a
90-second timeout limited to read-only `--get-file` exports. It returned
`GDNEXT 66`; the independent `GDBK02` probe returned `GDBLOCK 42`, confirming
the prior data prefix and erased GD02 target. Each temporary RAM Python
program was removed before the next phase. The single GD02 writer returned
`NATIVE 42`; separate postflight returned `GDNEXT 67`, rechecked all 13
visible archived exports, and left no temporary RAM Python program. No Reset
RAM, GarbageCollect, or GD03 stage ran. The GD02 writer-intent file remains.
The 12-event journal is under ignored
`.build/usb-control/v7-hardware-probe-2026-12-29-a/v7-GD02.jsonl` and ends
with hash `fbf97cb1609a0639f37b2951abdb1e5c290124ba015547f768967f341718c3a5`.
Saved result screenshot SHA-256 values are
`af58d1836cb9f6f7a3cb0f0ac004ef99363f7354cf10a91ba884799b0805d512`
for `GDBLOCK 42`, `2b5f35498e8614c9990a112dc4c03201da4c9cd2499b122b5b5076452debc986`
for `NATIVE 42`, and
`ecbc11b82212384cccf31bbd694111f64d689846739c1172e1b03cb0406d2a50`
for `GDNEXT 67`. This confirms only the third 256-byte v7 data block on
hardware; later stages still need separate guards and validation.

An independent read-only audit validated the 12-event GD02 journal and all
four screenshot hashes. The one writer ran about 95 seconds after preflight
and 50 seconds after the safety probe, within both five-minute gates. The
GD02 intent fields match the package, device, parent, and program; no
ambiguous event or lock remains. The USB log shows one GD02 transfer/run and
five complete 13-variable backup checks. Its partial exports from the first
timed-out preflight contain no calculator-program transfer.

The first GD03 read-only preflight returned `GDNEXT 67` and its temporary
RAM program was removed. The following safety phase stopped **before**
transferring `GDBK03`: read-only `--get-file Image4` timed out after 90
seconds while re-exporting the visible Archive variables. The GD03 journal
contains only its bound parent, backup, and preflight events; it has no safety
result or writer start. No GD03 intent or stage lock exists. A following
read-only device-info query could not configure COM4 and returned the same
device-not-functioning `PermissionError` as the earlier timeout. A fresh
preflight will be required after USB recovers; the old status is not reused.

After USB recovery and review of the two-pass backup gate, GD03 completed
on the physical calculator in separate guarded phases. Fresh read-only
preflight returned `GDNEXT 67`, and the independent target probe returned
`GDBLOCK 42`. Each temporary RAM Python program was removed before the next
phase. The single GD03 writer returned `NATIVE 42`; read-only postflight
returned `GDNEXT 68`. The 13 visible archived variables matched the saved
backup before the write and after postflight. The final `GDNEXT` RAM program
was removed, leaving the RAM Python directory empty. The SHA-chained journal
is `.build/usb-control/v7-hardware-probe-2026-12-29-a/v7-GD03.jsonl`, ending
at `f8bc7fdf57dc572132926be19699c6dac7883c72580197e22d65138d459ad6ca`.
The writer-intent file remains to prevent replay. This confirms the fourth
256-byte GCFIXD data block only; no Reset RAM, GarbageCollect, or later v7
stage was run.

An independent read-only audit verified the 12-event GD03 journal, its GD02
parent link, all five saved screenshot hashes, exactly one writer transfer/run,
and the retained intent. The fresh preflight and safety screens were 82 and
51 seconds old at the writer, within the five-minute gates. It found no
ambiguous event or remaining stage lock.

The reviewed GD04 continuation then completed on hardware. Fresh read-only
`GDNEXT 68` and `GDBLOCK 42` results preceded one `NATIVE 42` writer result;
postflight returned `GDNEXT 69`. The 13 visible archived variables matched the
saved backup before the write and after postflight. All temporary RAM Python
programs were removed. Its journal is
`.build/usb-control/v7-hardware-probe-2026-12-29-a/v7-GD04.jsonl`, ending at
`2f3a0c01ec6344d6926e0147668c9f0be4dd6e7962d76a72c439c3552cc2a30c`.
The GD04 writer intent remains to prevent replay. No Reset RAM,
GarbageCollect, or later v7 stage ran during this check.
An independent audit verified the 10-event GD04 journal, four screenshots,
writer intent, one transfer/run, and the two new 13-variable backup passes.
The fresh probes were 85 and 53 seconds old at the writer. No ambiguity or
remaining stage lock was found.

The reviewed GD05 continuation completed on hardware with fresh read-only
`GDNEXT 69` and `GDBLOCK 42`, one `NATIVE 42` writer result, and read-only
postflight `GDNEXT 70`. The 13 visible archived variables matched the saved
backup before and after the write. All temporary RAM Python programs were
removed. Its journal is
`.build/usb-control/v7-hardware-probe-2026-12-29-a/v7-GD05.jsonl`, ending at
`d10865257849542e9712e96b75a0dbf0c5d9357dcd62e02e568f692393aae0ec`.
An independent audit verified the 10-event chain, four screenshots, intent,
one writer transfer/run, and both full backup passes. No lock or anomaly
remains. No Reset RAM, GarbageCollect, or later v7 stage ran in this check.

The reviewed GD06 continuation completed on hardware with fresh read-only
`GDNEXT 70` and `GDBLOCK 42`, one `NATIVE 42` writer result, and read-only
postflight `GDNEXT 71`. The 13 visible archived variables matched the saved
backup before and after the write. All temporary RAM Python programs were
removed. Its journal is
`.build/usb-control/v7-hardware-probe-2026-12-29-a/v7-GD06.jsonl`, ending at
`836d7dc4a743c9d0a10d3a73e8b100ed6ee7967c502a63189f474d463d333a37`.
An independent audit verified the 10-event chain, four screenshots, intent,
one writer transfer/run, and both full backup passes. No lock or anomaly
remains. No Reset RAM, GarbageCollect, or later v7 stage ran in this check.

The reviewed GD07 continuation completed on hardware with fresh read-only
`GDNEXT 71` and `GDBLOCK 42`, one `NATIVE 42` writer result, and read-only
postflight `GDNEXT 72`. The 13 visible archived variables matched the saved
backup before and after the write. All temporary RAM Python programs were
removed. Its journal is
`.build/usb-control/v7-hardware-probe-2026-12-29-a/v7-GD07.jsonl`, ending at
`ac489b7dde2738752938ecb87256f7a430fa4057f71d0b003dea91e83b756c48`.
An independent audit verified the 10-event chain, four screenshots, intent,
one writer transfer/run, and both full backup passes. No lock or anomaly
remains. No Reset RAM, GarbageCollect, or later v7 stage ran in this check.

A separate supervised read-only Archive trial verified automatic RAM cleanup.
The GD07-bound `GDNEXT` probe returned `72`; the trial deleted only the new
RAM Python variable `GDNEXT` and its controller checked that the complete file
directory matched its pretrial listing. The RAM Python directory was
independently confirmed empty. The six-event trial journal is
`.build/usb-control/v7-gd07-cleanup-trial-2026-12-30-a/cleanup-trial.jsonl`,
ending at `f115e5df6f9f940436a20252ea758d6658b3732b87aef1585274ac530b634cff`.
An independent audit verified the journal and matching directory hashes, but
the raw before/after listings were not saved for separate comparison. This
trial made no flash write and did not enable the grouped installer.

The reviewed GD08 continuation completed on hardware with fresh read-only
`GDNEXT 72` and `GDBLOCK 42`, one `NATIVE 42` writer result, and read-only
postflight `GDNEXT 73`. The 13 visible archived variables matched the saved
backup before and after the write. All temporary RAM Python programs were
removed. Its journal is
`.build/usb-control/v7-hardware-probe-2026-12-29-a/v7-GD08.jsonl`, ending at
`902a6c1896e45192447a05dbd1561392d67dc70e2c0638da43060d2e3417e03d`.
An independent audit verified the 10-event chain, four screenshots, intent,
one writer transfer/run, and both full backup passes. No lock or anomaly
remains. No Reset RAM, GarbageCollect, or later v7 stage ran in this check.

The reviewed GD09 continuation completed on hardware with fresh read-only
`GDNEXT 73` and `GDBLOCK 42`, one `NATIVE 42` writer result, and read-only
postflight `GDNEXT 74`. The 13 visible archived variables matched the saved
backup before and after the write. All temporary RAM Python programs were
removed. Its journal is
`.build/usb-control/v7-hardware-probe-2026-12-29-a/v7-GD09.jsonl`, ending at
`6fe5d57e9b7fb565d78eb8dcd5fd5ea4ffbd3c19b043ccacbba299e2c88c85a9`.
An independent audit verified the 10-event chain, four screenshots, intent,
one writer transfer/run, and both full backup passes. No lock or anomaly
remains. No Reset RAM, GarbageCollect, or later v7 stage ran in this check.

The reviewed GD10 continuation completed on hardware with fresh read-only
`GDNEXT 74` and `GDBLOCK 42`, one `NATIVE 42` writer result, and read-only
postflight `GDNEXT 75`. The 13 visible archived variables matched the saved
backup before and after the write. All temporary RAM Python programs were
removed. Its journal is
`.build/usb-control/v7-hardware-probe-2026-12-29-a/v7-GD10.jsonl`, ending at
`9fc0e45e76f3c465748ed2a638d2c8916133a9e222049edbba07dfc38bee8b11`.
An independent audit verified the 10-event chain, four screenshots, intent,
one writer transfer/run, and both full backup passes. No lock or anomaly
remains. No Reset RAM, GarbageCollect, or later v7 stage ran in this check.

The GD11 preflight returned `GDNEXT 75` and the independent target probe
returned `GDBLOCK 42`. After a complete prewrite 13-variable backup, the
guarded writer command timed out while capturing its **selected-program**
screenshot. COM4 then failed to open. The GD11 journal ends with
`block_writer_ambiguous` at
`3aeb8ecc6109d721f7c333c707418c5624e14cbf07fe4e64a3607bf664e36826`.
The lower USB event log has `before_transfer` for GD11 but no `before_run`
or result capture. The controller records `before_run` immediately before
sending the Run key, so this indicates it did not send that key; it still does
not prove the hidden flash target's state. The one-use GD11 intent
remains, and the command must not be retried. No GD11 postflight, Reset RAM,
GarbageCollect, or later stage has run. An independent audit verified the
journal, screens, intent, and absence of `before_run`. After USB reconnects,
the first recovery pass is limited to device info, directory, and screenshot;
it must preserve the journal, intent, and any GD11 RAM script.

## Latest GCFIXB observations

The GCFIXB continuation has now run on the physical TI-84 Evo through COM4.
All twelve 256-byte stages `GB1A`–`GB3D`, then `GBR`, `GBT`, and `GBH`, showed
`NATIVE 42`; read-only `GBSTAT` confirmed all four data blocks, and `GBPOST`
printed `GBPOST 42 OK 0x3b3f6da3 0 255`. The initial Python quit immediately
after activation caused a RAM clear before the new hook had booted. After that
boot, the same GBPOST result held and quitting Python returned to Home without
clearing RAM; the RAM GBPOST variable remained listed. EvoColor opened after
the RAM clear. SmartPad was not opened with USB connected, per the owner's
instruction. `Mem Management/Delete... > Apps` opened normally before a new
GarbageCollect and listed EvoColor and SmartPad. The owner then ran one OS
Catalog GarbageCollect, which returned normally; the USB screenshot displayed
`GarbageCollect Done`. All 13 visible archived variables re-exported afterward
were byte-for-byte identical to the pre-GC copies. The owner reopened
`Mem Management/Delete... > Apps` after GC; a USB screenshot showed the list
without a RAM clear and included EvoColor and SmartPad. EvoColor opened its
blue-plus screen and exited after GC. Thirteen idle screenshots over about
17 seconds showed an unchanged muted-blue icon; the selected icon showed
cyan, differing in 1,080 pixels. The owner then ran one OS Reset RAM after
GarbageCollect: it returned to Home with EvoColor visible, confirmed by USB
screenshot. All 13 visible archived variables re-exported byte for byte
identical after that reset (255,989 bytes). The owner then power-cycled the
calculator normally; EvoColor remained visible, and a USB screenshot again
showed its fifth-row tile. The direct serial
workflow and screenshots are
documented in
`docs/USB_CONTROL.md` and ignored `.build/usb-control/`.

Before the next GarbageCollect, 13 visible archived variables were exported
read-only over COM4 into ignored `.build/usb-control/pre-gc-backup/`. That
folder contains seven Images, `EzDcSave`, `TI_DRAW`, `TI_IMAGE`, `APPIMG`,
`EVCAPP`, `ICOAPP`, and `sha256.json` with their file sizes and hashes. The
post-GC exports and matching manifest are in
`.build/usb-control/post-gc-backup/`. The hidden GCFIXB Archive record was
verified by GBPOST before GC, not exported as a normal variable.

## Earlier GCFIXA observations

All seven physical-order `PF` stages returned `NATIVE 42`, and postflight
returned `GCFIX 42 OK 0x13123db4 0 255`. The next ArchiveLayout run returned
`ARCHIVE 42 5 12 16522036`, stopping at retired GCBOOT as designed. The owner
reported a RAM clear while quitting Python. Both Apps appeared afterward,
then disappeared after another ArchiveLayout run and exit with `2nd` +
`mode`, without a visible RAM reset. Earlier, one hardware GarbageCollect
completed with EvoColor still present, but opening `Mem Management/Delete... >
Apps` afterward cleared RAM. These are owner-reported screens and actions;
the exact hardware RAM state was not captured. The GCFIXB follow-up was
first validated in the emulator. Its `deliver/GcHomeFix15/GBSPAN.py` and
`GBOLD.py` read-only preflights are prepared for this exact layout; the first
physical results matched: `ARCHCHAIN 42 0 15 14 16513212` (also after an
unexpected RAM clear on power off/on) and `GBOLD 42 0x13123db4`. `GB0.py`
then returned `NATIVE 42`. Opening `GB1.py` in Python cleared RAM before any
result; both Apps remained visible. The read-only `GBSTAT.py` then printed
`GBSTAGE 42 1 0 0 0 0` and `GBSTATUS 255 255 255`: GB0 is complete, the
second block was erased, and the old hook was still active. The short
continuation at `deliver/GcHomeFix15Small/` subsequently completed on
hardware; the original `GB1.py` was not retried.

These are owner-reported calculator screens from 2026-12-27 and 2026-12-28,
plus Windows USB enumeration. They are distinct from disposable emulator flash
evidence.
The owner clarified that the programs were from a slightly newer MicroCAS
package than the public download at cas.connerglover.com, and those programs
were deleted before this SmartPad test. No full device Archive export was made
available. The public package is not a byte-for-byte backup of this calculator.

| Step | Observation | What it establishes |
| --- | --- | --- |
| USB and OS | Windows reported `USB\\VID_0451&PID_E018`, TI-84 Evo, COM4. The owner read OS `7.1.0.4421`. | The connected device reports the pinned OS version. USB enumeration is saved in ignored `.build/hardware-usb-detection-2026-12-27.json`. |
| Read-only Archive scan | `ArchiveLayout.py` printed `ARCHIVE 42 0 10 16531352`. `ArchiveSpan98304.py` printed the same line. | Ten physical headers were followed; the 98,904-byte candidate footprint read erased. |
| First SmartPad install | `SmartPadCandidate10.py` printed `NATIVE 42` (SHA-256 `6fd42ff1cd68c9c4ba8ec5a48edd96fec1857cd74ab7a403a70bba6a5e893919`). | The guest installer reported two completed Archive writes. |
| Ordinary off/on | No `EVOAPP` tile. `BootState10.py` printed `BOOT 42 591746098 591746098 0 1049600`. | Both Archive headers were present, but the extra launcher pointer was zero and VTOR was stock after this off/on cycle. |
| Read-only scan after off/on | `ARCHIVE 42 0 12 16529216`. | The two records persisted; the next header moved down exactly 2,136 bytes. |
| Guest `Reset RAM` | An `EVOAPP` tile appeared. Opening it looked like SmartPad to the owner. | The unsigned relocated SmartPad launched from the extra tile after a real RAM reset. This is a visual owner report, not a recorded instruction trace. |
| After closing SmartPad | The extra tile disappeared. `BootState10.py` printed `BOOT 42 591746098 591746098 16530008 538181632`. The owner thinks `2nd`+`mode` was used to close it. | Launcher pointer and relocated VTOR remained active, while Home no longer showed the tile. The emulator reproduced tile loss on exit and a stale seventeenth source-slot word was identified. |
| Retirement of first hook | `RetireSmartPad10.py` printed `NATIVE 42` (SHA-256 `0d3452e21bbc2656ec4b83bc66a77abcd9b174864fcb2d59a008929583cdc6e3`). | The exact retirement payload reported success. The later scan found an unexpected retired preexisting record, so the flash state needs more inspection before compaction. |
| Post-retirement read-only scan | After another `Reset RAM`, `ArchiveLayout.py` printed `ARCHIVE 42 5 9 16531896`. | The first retired header encountered is 544 bytes *above* the original free address, so it is a preexisting record rather than either of the two new exploit records. Do not run GarbageCollect until that record is identified and its data preservation is handled. |
| Retired-record status | `RecordStatus10.py` produced `RECORD 42 59176098 0 500`, `NAME 42 464`, and `EXPLOIT 0 0` as transcribed by the owner. | The older record reports status 0 and a 500-byte data length; both exploit status bytes are also zero. The transcribed magic value may have lost a digit, so it is not used as an exact-match assertion. |
| Retired-record prefix | `RecordDetail10.py` produced `D0 0x0 0x440a02`, `D1 0x445a4508 0x1`, `D2 0x1e8 0x18`, and `D3 0x1d0 0x0`. | Its first 32 data bytes do not match the tested archived Python source prefix. The record is not yet identified. |
| Retired-record identity | `RecordIdentity10.py` produced `IDENT 42`; `H0 0x0 0xa`, `H1 0x8 0x10`, `H2 0x7ae804 0x63e803`; `D4 0x0 0x200`, `D5 0x28000000 0xff32`, `D6 0x43340000 0x42c80000`, and `D7 0x3f800000 0x0`. | Header type `0x0a` maps to external variable type 8 in the pinned firmware's table at `0x0044a938`. This is an AppVar, not a Python source program or compiled MicroCAS module. Its specific name and contents remain unconfirmed. |

The initial scan counted ten active records before installation. The later scan
counted nine active records before the older retired header. Thus this header
was not reported retired by the initial scan; exactly when and why its status
changed is still unknown. The owner's earlier deletion of MicroCAS programs
does not by itself explain that change.

The corrected Home hook reopens SmartPad after exit and after `Reset RAM` in
the emulator. `tools/validate_smartpad_reinstall.py` retired both old records,
ran guest GarbageCollect, restored `ARCHIVE 42 0 10 16531352`, installed the
corrected hook, and reopened SmartPad after exit and `Reset RAM` on disposable
flash. Its evidence is in ignored `.build/smartpad-reinstall-9lnbizzd`.
That recovery sequence has not yet been completed on the calculator. The
unexpected retired preexisting record requires a read-only inspection first.
`RecordIdentity10.py` reads the retired header metadata and another 32 data
bytes. Its focused synthetic emulator trial left Archive and signed images
unchanged. `ArchiveRecordBackup10.py` copies the full 544 bytes of the retired
record (500 data bytes plus 44-byte header) into two new RAM lists, `EVB01`
and `EVB02`, as 182 packed 24-bit integers. The list write was tested against
a host-seeded fake type-10 record in the emulator. The program checks the
copied list values and prints a 32-bit FNV-1a fingerprint. Its test left
Archive and signed image bytes unchanged, but has no physical result yet.
Both lists must be exported before another `Reset RAM` or GarbageCollect.

The owner ran the backup program on the calculator and reported
`BACKUP 42 100 82 0x58c870bd`. Both `.8xl2` lists were exported through
WebTILP. `tools/decode_archive_record_backup.py` checked both Evo checksums,
decoded all 182 packed list values, and reconstructed the 544-byte record.
Its FNV-1a value matches the calculator; SHA-256 is
`02d6e5bcebbe15f58778063837dff973bacb154ba7a00e95a08f78b7e2ce3ec3`.
The raw copy and decoder report are kept under ignored
`.build/hardware-retired-record-2026-12-27/`. The record contains the strings
`EZD`, `RAW VOLTAGE`, and `VOLTAGE`, consistent with EasyData data. The exact
reason it became retired during the trial is unknown.

WebTILP also exported the visible `TI_DRAW` and `TI_IMAGE` modules (CBOR type
18) and the RAM diagnostics. This does not account for every one of the nine
active Archive headers; the visible directory and physical Archive chain are
different evidence. Do not claim a full device backup.

The first replacement candidate was built for ten live records and must not be
used after compaction. `tools/validate_hardware_appvar_recovery.py` modeled
nine synthetic live records at the observed aggregate address, inserted the
verified retired AppVar bytes and both retired exploit records, then used the
guest OS GarbageCollect command. It preserved the nine live programs and
signed images, produced `ARCHIVE 42 0 9 16531896`, installed a newly derived
corrected SmartPad hook, reopened SmartPad after exit, and launched it after
guest `Reset RAM`. This is emulator evidence with synthetic live content;
physical behavior required a separate check. The local ignored
`deliver/SmartPadCandidate9Fixed.py` has SHA-256
`457842a7878f389a292792115616678e221c8af56bd9ae0beca91a9223f44dab`.
Only use it if a fresh physical Archive scan reports the exact nine-record
status-0 line above.

The owner subsequently ran physical OS GarbageCollect. The read-only scan
returned `ARCHIVE 42 0 10 16531352`, not the emulator fixture's nine-record
line. `RecordStatus10.py` then reported
`RECORD 42 591746098 255 500`, `NAME 24 464`, and `EXPLOIT 255 255`.
Thus the header at the former AppVar position is active again with the same
500-byte length and data words at offsets 20 and 24, while both prior exploit
status slots are erased. This is consistent with the OS retaining a newer
active 500-byte AppVar copy below the retired one; its complete bytes and the
reason for replacement are not established. The ten-record corrected candidate
matches the observed free address and has passed emulator tests.
`SmartPadCandidate10Fixed.py` (SHA-256
`9149c17eebab3f8ddcc26e04562caa22e26e01cf8245436113af45ab562199f1`)
printed `NATIVE 42` on the calculator. After `Reset RAM`, the owner saw the
`EVOAPP` tile, opened it and recognized SmartPad. `Y=` quit returned to Home,
and the tile opened SmartPad a second time. During the first opening the
calculator was connected to a PC; the owner reported that SmartPad would not
let them leave until unplugging USB, which supports that the screen was
interactive. These are visual owner reports, not hardware instruction traces.
With SmartPad closed and USB unplugged, the owner also performed an ordinary
power off/on; `EVOAPP` remained visible and opened SmartPad again.
The owner then ran a second physical OS `Reset RAM` and reported that the
`EVOAPP` tile still appeared and opened SmartPad. No physical Archive readback
or instruction trace accompanied this check.
The nine-record candidate must not be used on this layout.

The installed SmartPad was validated across `Reset RAM` and ordinary off/on,
but Archive changes above its records remain untested on hardware. A later
disposable emulator hub trial found that deleting an older archived program
with a fixed-count boot hook caused a reset loop; `GarbageCollect` moved an
active hook and also caused resets. Until the current single-App installation
has its own deletion and compaction recovery validated, avoid deleting older
Archive variables or running `GarbageCollect` while SmartPad is installed.
In a synthetic ten-record emulator copy matching the reported free address,
retiring one older record's status byte made this exact fixed-count installer
enter a reset loop. A new dynamic-count build survived that retirement and
`Reset RAM` in the emulator, but the subsequent guest `GarbageCollect` moved
its hook and caused resets. Neither change was tested on this calculator.

A separate staged two-App migration passed on a **synthetic** twelve-record
emulator fixture matching the reported post-SmartPad free address. Its 27 guest
Python writes left the older SmartPad hook and all older Archive records
unchanged; intermediate cold boots still opened SmartPad, and the final hook
opened unsigned relocated SmartPad and EasyData after guest `Reset RAM`.
Evidence: ignored `.build/stacked-dual-tiles-t8xgs7ul/summary.json`. This is
not a copy of the calculator's complete Archive, and no migration stage was
transferred to the device. The physical SmartPad installation remains the
only hardware result for this layout; do not run the staged migration or
`GarbageCollect` on the calculator from this evidence alone.

A smaller source-built EvoColor migration also passed in the synthetic
twelve-record emulator fixture. Three guest writes added a new 4,096-byte
holder and hook while preserving the older SmartPad records and signed
images. Both unsigned Apps opened after two guest `Reset RAM` cycles, and
EvoColor responded to Up and `Y=`. Evidence: ignored
`.build/stacked-original-app-x5fj4knn/summary.json`. This candidate has not
been transferred to hardware; the device's complete Archive still lacks a
backup and its actual free span has not been rechecked after the second reset.

`deliver/ArchiveInventory.py` is a read-only header inventory prepared for
the next physical check. It copies at most 32 Archive headers into its RAM
payload and, for a valid chain of at most 20 records, saves addresses, sizes,
types, status bytes, and header fingerprints in the temporary RAM list
`EVIAB`. It prints `INVENTORY ...` and `EVIAB <count> <fingerprint>` so an
exported WebTILP list can be checked by `tools/decode_archive_inventory.py`.
`tools/validate_archive_inventory.py` ran the delivered program on synthetic
post-SmartPad emulator flash, exported the list through guest USB, decoded it,
and confirmed all twelve header addresses and lengths against the flash copy.
Signed images and Archive bytes were unchanged. Evidence: ignored
`.build/archive-inventory-qe08zjaq/summary.json`. Record data bytes are not
included in `EVIAB`.

On 2026-12-28, the owner ran `ArchiveInventory.py` on OS 7.1.0.4421. It
reported `INVENTORY 42 0 12 16529216` and `EVIAB 75 0x2cf54caf`. The exported
`EVIAB.8xl2` checksum and FNV matched. Its first seven live type-5 records use
token codes E8B0 through E8B6, which WebTILP displays as `Image1` through
`Image7`. The owner exported all seven images, `TI_DRAW`, `TI_IMAGE`, and the
`EzDcSave` AppVar. `tools/verify_archive_exports.py` validated each Evo file
checksum and matched its name, type, and data length to the inventory. The
AppVar export's data also matches the preserved older retired AppVar copy.
The exports and report are in ignored `.build/hardware-archive-export-2026-12-28/`;
the inventory is in `.build/hardware-archive-inventory-2026-12-28/`. These ten
files preserve the visible user records, but the current physical flash data
hashes have not yet been compared and the two exploit records are not WebTILP
exports. Do not describe this as a full flash or device backup.

`deliver/ArchiveDataHashes.py` is a read-only physical probe. It reads
the active Archive record payloads and stores their FNV-1a values in the
temporary RAM list `EVHAA`. `tools/validate_archive_data_hashes.py` confirmed
all twelve guest hashes and an exported list against synthetic emulator flash
without changing Archive or signed images. The owner ran it on hardware and
reported `HASHES 42 0 12 16529216` and `EVHAA 27 0x36b1f986`, then exported
`EVHAA.8xl2`. `tools/verify_hardware_data_hashes.py` checked its Evo checksum
and printed FNV against all ten WebTILP exports and the expected two corrected
SmartPad record payloads. All twelve data hashes matched. The result is in
ignored `.build/hardware-archive-export-2026-12-28/data-hash-verification.json`.
This verifies the preserved user records against current Archive data without
claiming a complete flash backup or predicting future compaction behavior.

The initial staged EvoColor candidate used a 4,096-byte `EVCOL0.py` data stage,
followed by the retained `deliver/EVCOL1.py` and `deliver/EVCOL2.py`. Every
stage checks the two installed SmartPad header fingerprints from the physical `EVIAB` inventory
before writing. Stage 0 writes a 4,096-byte holder only into erased Archive;
stage 1 writes its header; stage 2 checks the completed holder fingerprint
before writing the new boot record. The three stage SHA-256 values are
`c11f99ab454f4cc0c63e5c987cd479f0f9c79edaa28db6812579175641d0acd2`,
`2b69001923c9e31933231a0041b0e2683bdb0aaa4979ca9464f18af73ae671c4`,
and `0ed2ec6c1edf6e5a9201f15d57db807c98122e71f5ce0f1aa2f790f487450796`.
`tools/probe_stacked_original_app.py` ran these exact generated files on a
synthetic twelve-record emulator fixture: EvoColor and the older SmartPad
opened before and after two guest Reset RAM cycles, with older Archive and
signed images unchanged. Evidence is in ignored
`.build/stacked-original-app-tndt71rl/summary.json`. The large first stage was
removed from `deliver/` after its physical crash; the historical source is
preserved in Git history at `012bfa2`.
`tools/validate_stacked_header_guard.py` also changed one padding byte in the
installed SmartPad header on disposable emulator flash. The retained small first
stage printed `NATIVE 46` and changed neither Archive nor signed images;
the current test evidence is in ignored `.build/stacked-header-guard-aamjueyt/`.

The owner ran `EVCOL0.py` on the physical calculator. It did **not** print a
`NATIVE` result: the screen went black, showed a black loading screen, and
showed a RAM-reset message. The owner then saw Home with the existing `EVOAPP`
tile still visible. Later checks confirmed the old tile could reopen. No later
stage was run until the Archive span was read back. This first attempt did not
establish a physical EvoColor installation. The emulator's 4,096-byte write
success did not predict this hardware behavior.

`deliver/EVCSTAT.py` is a 320-byte native read-only diagnostic prepared for
that readback. It hashes sixteen successive 256-byte blocks in EVCOL0's target
and prints `STAGE0 42 <matching> <erased> <other>` hexadecimal bit masks.
Matching and erased can overlap where the expected bytes are all `ff`.
Emulator trials distinguished erased, complete, and a 1,024-byte prefix
without changing Archive or signed images. Evidence is in ignored
`.build/stage0-status-83h2vyh0/`.

The physical probe printed `STAGE0 42 0xffcc 0xffff 0x0`, exactly the erased
control. The subsequent read-only `ArchiveLayout.py` printed
`ARCHIVE 42 0 12 16529216`, the same layout as before EVCOL0. No EVCOL0
holder bytes were retained in its target, and no new Archive header appeared.
The crash location within Python or the native write path is unknown.

A separate six-stage candidate splits the same 4,096-byte holder into four
1,024-byte writes. On synthetic emulator flash, all six stages completed,
both EvoColor and SmartPad opened, and two guest Reset RAM cycles preserved
them. Evidence is in ignored `.build/stacked-original-app-h56sx3v3/`. This
does not explain the physical crash or prove the smaller stages on hardware.
Only the two needed 1,024-byte data stages remain in `deliver/EVC1K0.py` and
`deliver/EVC1K1.py`; their SHA-256 values are
`3f3b701e944a706751b01879642adfc28a2ec32902d6e8c4f3116807f36ece8e`,
and `6443cb9e27daee7156d53a098504d81106d05607d14f24811fe432cf841186ec`.
The owner ran `EVC1K0.py` and `EVC1K1.py` in order; each printed `NATIVE 42`.
Those two 1,024-byte stages cover all non-erased holder bytes. The two
remaining 1,024-byte stage contents are entirely `ff` and need no flash
write. A four-stage emulator trial using only `EVC1K0`, `EVC1K1`, the 44-byte
holder header, and the 556-byte boot record opened EvoColor and SmartPad
before and after two guest Reset RAM cycles while preserving older Archive and
signed images. Evidence is in ignored `.build/stacked-original-app-g8bzh95o/`.
The owner then ran the 44-byte `EVCOL1.py` holder-header stage, which printed
`NATIVE 42`. On the compact emulator intermediate flash, the corresponding
header chain has 13 live records, next header `0x00fc2714` (16525076), and an
erased 2,136-byte boot target. The physical read-only `ArchiveLayout.py` scan
then printed exactly `ARCHIVE 42 0 13 16525076`. At that checkpoint, the final
boot record had not yet been written.

An attempted WebTILP transfer of `EVCOL2.py` then caused a RAM reset before
the program ran. The owner reported that `EVOAPP` was still visible at Home.
The reloaded read-only `ArchiveLayout.py` printed the same
`ARCHIVE 42 0 13 16525076`, so no boot header was appended. The owner
suspected accumulated RAM programs during transfer; that cause is unverified.
On one retry after the RAM reset, the owner transferred and ran `EVCOL2.py`;
it printed `NATIVE 42`. The subsequent read-only `ArchiveLayout.py` printed
`ARCHIVE 42 0 14 16524520`, the expected 14-record post-install layout.
The boot record was therefore present before the first physical Reset RAM.

The owner then used the OS `Reset RAM` command with USB unplugged and reported
seeing EvoColor's wide cerulean plus on a dark-blue background. This matches
the original App's expected launch appearance. `Up` changed it to red with a
yellow plus, and the owner returned to Home and opened the regular SmartPad
tile, exited with `Y=`, and reopened it. The owner could not find an `EVOAPP`
tile. That is consistent with this combined hook: the new EvoColor image takes
the one extra Home tile, while the old relocated SmartPad image is assigned to
the existing SmartPad launcher slot 8. The synthetic emulator Home table has
17 items, launcher slot 0 at `0x00fc2800`, and slot 8 at `0x00fc3a58`.
`deliver/APPSTATE.py` is a small read-only probe of those RAM pointers. The
owner ran it and reported `HEADERS 42 591746098 591746098`,
`APPS 42 16525312 16530008 17 0`, and
`VECTOR 42 538181632 442797`. Thus the new EvoColor record is in launcher
slot 0, the unsigned archived SmartPad record is in slot 8, and the RAM
vector table is active. The grid count was zero while the Python shell was
open; the Home source count remained 17. This establishes the physical
launcher pointers in addition to the visual App launches. The owner then used
the OS `Reset RAM` command a second time with USB unplugged and reported that
both EvoColor and the regular SmartPad tile still opened. With USB unplugged,
an ordinary power off/on also retained both launches. Neither this probe nor
the launch proves OS signature-verifier acceptance.

The post-install `ArchiveDataHashes.py` read-only probe was repeated for
the 14-record layout. Its synthetic emulator control returned
`HASHES 42 0 14 16524520` and `EVHAA 31 0x660062ab`, matching all guest flash
payloads and changing neither Archive nor signed images. The owner reported
`HASHES 42 0 14 16524520` and `EVHAA 31 0xfd1b9deb` on hardware, then
exported `EVHAA.8xl2`. Its Evo checksum and printed fingerprint matched.
`tools/verify_postinstall_data_hashes.py` compared every record: all ten saved
user variables still match the pre-install exports, and both SmartPad plus both
EvoColor payload hashes match the delivered bytes. The result is in ignored
`.build/hardware-archive-export-2026-12-28/postinstall-data-verification.json`.
This is an FNV-1a payload comparison, not a full device flash dump.

`payload/archive_stack_relocator.S` is an experimental 68-byte Thumb stub that
runs from the boot-time RAM copy and locates the current BOOTMARK record. In a
host-edited synthetic flash trial, both the original and an appended moved
entry reached their breakpoints without reset, and the moved case continued to
stock Home. `tools/probe_archive_stack_relocator.py` reproduces that result;
evidence is in ignored `.build/archive-stack-relocator-a7ci2r1y/`. The trial
did not invoke guest GarbageCollect, relocate the complete App hook, or test
hardware. The installed physical SmartPad remains vulnerable to Archive
compaction; continue to avoid GarbageCollect and Archive deletions.
`tools/probe_movable_boot_gc.py` then tested an isolated movable boot
continuation on host-patched synthetic flash. It retired one earlier record,
ran guest GarbageCollect, and found BOOTMARK moved from `0x00fc396c` to
`0x00fc9970` with its data byte-identical. Fresh boots before and after reached
stock Home with zero resets, and signed images were unchanged. Evidence is in
ignored `.build/movable-boot-gc-f0_pwg09/`. This continuation does not register
an App, rebase its image, or protect the installed hardware hook.

## Custom EvoColor icon upgrade

The custom-icon upgrade was built for the physical `ARCHIVE 42 0 14 16524520`
layout. Its five delivered stages and SHA-256 values are in
`deliver/IconUpgrade14.json`. The 4,096-byte holder includes an original
cyan-diamond icon; the new boot record keeps the relocated SmartPad launcher.
The generated stages check four existing record headers before writing, and
the boot stage also fingerprints the complete new holder. The exact five
delivered scripts installed on a synthetic fourteen-record emulator fixture:
both Apps opened before and after two guest RAM resets, the icon matched its
Archive asset pixel for pixel, and older Archive and signed images remained
unchanged. Evidence: ignored `.build/stacked-original-app-ptty5jpt/`. Separate
negative trials refused a changed header (`NATIVE 46`) and occupied target
(`NATIVE 45`) without changing flash; evidence is in ignored
`.build/icon-upgrade-guards-j592fieg/`. These fixtures do not contain the
calculator's complete Archive.

On hardware, the owner first reported `ARCHIVE 42 0 14 16524520` from
`ArchiveLayout.py`. The full 4,696-byte read-only span probe
`ArchiveIconSpan4096.py` returned the same line, indicating an erased target.
`ICON0.py` reported `NATIVE 42`. The first `ICON1.py` attempt cleared RAM
during WebTILP transfer, before execution. A read-only `ICONSTAT.py` check
returned `ICONSTAT 42 0xfccf 0xfffc 0x0`, matching a complete first stage and
erased second-stage bytes. The retry of `ICON1.py` and then `ICON2.py` each
reported `NATIVE 42`. The first run of the 44-byte `ICONH.py` header stage
cleared RAM. The Archive chain stayed at fourteen records, and the read-only
`ICONHEAD.py` probe returned `ICONHEAD 42 0x0 0x7ff 0x0`, confirming the
header was erased. `ICONH.py` then reported `NATIVE 42` on one retry, and
`ArchiveLayout.py` returned `ARCHIVE 42 0 15 16520380`. Finally, `ICONB.py`
reported `NATIVE 42` and a read-only Archive scan returned
`ARCHIVE 42 0 16 16519824`. With USB unplugged, the owner used OS Reset RAM
and reported that the cyan-diamond icon appeared, EvoColor opened to its blue
plus screen, and the regular SmartPad tile still opened. An ordinary off/on
retained the icon and both launches; the owner also reported another successful
RAM reset. The icon is therefore hardware-observed, while pixel-by-pixel
comparison remains emulator evidence. Do not run GarbageCollect.

After the launch checks, the owner ran the read-only `ArchiveDataHashes.py`
probe and exported its temporary RAM list. It printed
`HASHES 42 0 16 16519824` and `EVHAA 35 0xeae2dcc1`. The list fingerprint
matched the export. `tools/verify_icon_data_hashes.py` compared all sixteen
payload hashes: the fourteen pre-upgrade hashes were unchanged, and the new
`ICOAPP` and `BOOTICON` hashes matched the delivered bytes. The report is in
ignored `.build/hardware-archive-export-2026-12-28/icon-upgrade-data-verification.json`.
This is a read-only FNV-1a payload comparison, not a full flash dump.

### Apps memory-management glitch

The owner reported that opening `Apps` in `Mem Management/Delete...` with
`2nd` + `enter` caused a RAM clear on the current 16-record custom-icon
installation. The exact screen sequence after the clear and the App state
afterward were not recorded. This is a hardware observation, not an emulator
result. Avoid that menu on the current installation until it is reproduced
and diagnosed; no GarbageCollect test has been performed on this calculator.

The menu was then exercised separately in six synthetic emulator fixtures
using `2nd` + `toggle`, `2:Mem Management/Delete...`, nine Down presses,
and Enter on `0:Apps...`. Stock OS and the SmartPad-only unsigned App opened
the stock Apps list with zero resets. EvoColor-only, the two-App build before
custom icons, the current custom-icon build, and the GCBOOT migration each
requested one RAM reset and showed `RAM Cleared`. Archive and signed images
were unchanged in all six controls. Evidence:
`.build/apps-menu-regression-irjqrrev/summary.json`. This narrows the emulator
regression to the presence of EvoColor or its registration; it does not prove
which App field or OS routine causes the reset. The older GC migration does not
resolve this separate menu issue.

A later emulator trace stopped at the SecureFault handler: the Apps list called
EvoColor's fifth launcher callback, received a null App-information pointer,
then attempted to copy 196 bytes from address zero. The revised `GcSdk16`
candidate returns a RAM-resident EvoColor information block. A seven-case
regression, including the guest-installed revised candidate, opened its Apps
list with no reset and displayed EvoColor; the six earlier controls retained
their results. Evidence: `.build/apps-menu-regression-d_5qp2oi/summary.json`.
The owner has not tested this revision on hardware. Avoid the Apps list and
GarbageCollect on the current calculator installation until the controlled
hardware validation.
Selecting the EvoColor row in the revised emulator Apps list showed
`ERROR: VARIABLE` with “Variable cannot be moved either to or from Archive.”
It did not reset. Selecting stock SmartPad in the same stock OS menu produced
the same screen without a reset, so this error is not specific to EvoColor.
Other App management actions remain untested.

### GarbageCollect migration prepared for later hardware validation

A guarded `GCBOOT` migration candidate is packaged in
`deliver/GcUpgrade16/manifest.json`. Its five Python stages installed through
the emulator's USB/Python path on a synthetic 16-record fixture. Two guest OS
GarbageCollect operations preserved EvoColor, the unsigned SmartPad copy, the
custom icon, all active Archive payloads, and the signed images. Both Apps
worked in the same RAM session and after cold boot; a later Reset RAM
preserved them again. Nine refusal/resume cases also passed. Reports are under ignored
`.build/gc-upgrade16-validator-ootfh09r/` and
`.build/gc-upgrade16-guards-5djx_77f/`. The same candidate also showed a
cyan diamond when selected and muted blue when idle in the emulator;
`tools/validate_gc_hover_icon.py` checked 1,080 changed pixels and an
unchanged EvoColor App screen. This does not verify physical flash
behavior or the calculator's current Archive after the reported RAM clear.

Before any physical write, recheck the current Archive with the read-only
`deliver/ArchiveGcSpan3116.py` and six-header
`deliver/GcPreflight16.py`. The candidate requires exactly
`ARCHIVE 42 0 16 16519824` and `GCHEAD 42 OK`; any other result invalidates
the staged addresses. Repeat `deliver/ArchiveDataHashes.py`, compare its
`HASHES 42 0 16 16519824` and `EVHAA 35 0xeae2dcc1` lines with the prior
hardware baseline, and export `EVHAA` before a RAM reset. The package also
includes the read-only
`deliver/GcPostflight16.py`, which the emulator returned as
`GCPOST 42 OK 0xa0a24404 0 0 0` after migration. The additional read-only
`GcStageStatus16.py` distinguishes erased, completed, and partial stage data,
plus the three earlier hook status bytes. Six synthetic emulator states gave
the expected lines without changing Archive; evidence is in ignored
`.build/gc-stage-status16-di3k5zjj/summary.json`. The preflight and postflight
probes changed no Archive bytes in their emulator controls; reproducible
evidence is in ignored `.build/gc-probes16-1l25vxoa/summary.json`. Do not run the write stages or
GarbageCollect on hardware until the new read-only results and backup state
are reviewed.

### SDK runner variant awaiting hardware validation

`deliver/GcSdk16/` adds an `EVOP/1` Archive program runner to the GCBOOT
migration. It targets the same reported 16-record layout but uses a larger,
4,096-byte record. Its six guarded stages and nine refusal/resume cases passed
in synthetic emulator flash. A transferred example launched after two guest
GarbageCollect cycles, both immediately and after cold boot. Removing and replacing carriers selected the
remaining valid program or restored EvoColor. OS Reset RAM kept the runner,
EvoColor, and unsigned SmartPad available. The custom icon changed between
selected and idle states after compaction. The `APPIMG` read-only Archive
example opened before and after compaction. Read-only preflight, stage, and
postflight probes left Archive unchanged in emulator controls. The current
runner also returns Home on program errors. Evidence for the current package
is in ignored `.build/gc-sdk16-vgddcjuw/`,
`.build/gc-sdk16-guards-njuxp_l5/`, `.build/evop-runner-gbw5yrfh/`,
`.build/gc-sdk-reset-l61i7xd5/`, `.build/gc-hover-pair-9ww3tunt/`,
`.build/gc-sdk-stage-status16-r57tt7fn/`, and
`.build/gc-sdk-probes-vl6fami9/`. The postflight line for these exact bytes
is `GCPOST 42 OK 0xbc55a030 0 0 0`. The revised Apps list opened before and
after guest GarbageCollect without a reset. Selecting EvoColor produced the
same variable-management error as selecting stock SmartPad.
After the second compaction, the Apps list still opened without a reset and
the custom icon still changed across 1,080 pixels between selected and idle;
evidence is in `.build/apps-menu-regression-i3zru7kx/` and
`.build/gc-hover-icon-bh5tvdyr/`.

A closer emulator trial rebuilt the calculator's first ten Archive records by
transferring the seven saved Image files, both Python modules, and `EzDcSave`
through guest USB. All twelve available header fingerprints and all sixteen
read-only payload hashes matched the calculator's reported inventory. The six
existing exploit records were copied from the validated emulator fixture, then
the guarded six-stage runner installed through guest Python. Two guest
GarbageCollect cycles preserved every active record and both signed images;
Home and an independently transferred EVOP program worked in the current RAM
session and after cold boot. The
second cycle followed a guest USB deletion of `Image1` in disposable emulator
flash; only its Archive status byte changed before compaction. The Apps list
opened without reset, and selected/idle icon colors still differed by 1,080
pixels. Removing the transferred program through guest USB afterward restored
EvoColor. Evidence: `.build/physical-export-fixture/summary.json`,
`.build/gc-sdk16-w3qiu6_2/summary.json`,
`.build/gc-physical-exports-gx9zzx0m/summary.json`,
`.build/apps-menu-regression-urgssq5a/summary.json`, and
`.build/gc-hover-icon-2w75w579/summary.json`. This is a reconstruction from
exports and read-only hashes, not a full physical flash dump or device GC test.

This variant has completed its guarded staged installation on the calculator,
but has **not** been compacted there. The revised Apps menu callback still
needs a physical check.

Fresh read-only hardware preflight returned `ARCHIVE 42 0 16 16519824`,
`GCHEAD 42 OK`, `GCSTAGE 42 0 0 0 0 0`, `OLD 255 255 255`,
`HASHES 42 0 16 16519824`, and `EVHAA 35 0xeae2dcc1`. The newly exported
`EVHAA` file has the same SHA-256 as the prior export and all sixteen record
hashes match the saved hardware baseline. Decoder evidence is
`.build/hardware-gc-preflight-2026-12-28/summary.json`. This establishes the
guarded starting layout; installer execution and GC behavior still require
separate hardware results.

The owner ran `deliver/GcSdk16/GC0.py` on the calculator and reported
`NATIVE 42`. The subsequent read-only stage probe reported
`GCSTAGE 42 1 0 0 0 0` and `OLD 255 255 255`: the first 1,024-byte block is
complete, the other blocks are erased, and the three old hooks are still
active. This is an intermediate installation state; no Reset RAM or
GarbageCollect result has been reported for the SDK runner yet.
`GC1.py` then returned `NATIVE 42`; its stage probe reported
`GCSTAGE 42 1 1 0 0 0` and `OLD 255 255 255`.
`GC2.py` returned `NATIVE 42`; its stage probe reported
`GCSTAGE 42 1 1 1 0 0` and `OLD 255 255 255`.
`GC3.py` returned `NATIVE 42`; its stage probe reported
`GCSTAGE 42 1 1 1 1 0` and `OLD 255 255 255`.
`GCH.py` returned `NATIVE 42`; its stage probe reported
`GCSTAGE 42 1 1 1 1 1` and `OLD 255 255 255`.
`GCR.py` returned `NATIVE 42`; its stage probe reported
`GCSTAGE 42 1 1 1 1 1` and `OLD 0 0 0`. The fixed-address boot hooks are
retired. GCBOOT's boot behavior still awaits a physical reset check.
The read-only postflight returned `GCPOST 42 OK 0xbc55a030 0 0 0`, matching
the packaged SDK runner record and retired-hook state.
After USB was unplugged, the owner ran the OS `Reset RAM` command. It returned
to Home with EvoColor's cyan-diamond tile; the owner reported that EvoColor
and the regular SmartPad both functioned. This is the first physical boot of
the GCBOOT runner, not yet a physical GarbageCollect result.
The owner then opened `Mem Management/Delete... > Apps` without a RAM clear
and returned Home. The previously reported Apps-list glitch did not recur in
this test. Other App management actions were not tested.
The selected EvoColor icon remained solid cyan. When another Home tile was
selected, the owner saw the EvoColor diamond flicker between cyan and muted
blue, mostly cyan; reselecting EvoColor restored solid cyan. This contradicts
the emulator's static idle screenshot. The custom idle-state redraw needs a
hardware-timed fix before the icon behavior can be considered complete.
The owner ran the calculator OS Catalog `GarbageCollect` once with USB
unplugged. It finished normally, returned to Home, and EvoColor was still
present. In the same RAM session, EvoColor opened to its blue-plus screen and
the regular SmartPad opened and returned Home. Opening `Mem Management/Delete...
> Apps` afterward cleared RAM. The calculator returned to Home normally, and
the owner reports that EvoColor and regular SmartPad remain visible and open.
This is a physical post-GC regression despite the pre-GC Apps list opening
normally. No post-GC Archive readback or deliberate Reset RAM test has been
performed. Avoid another Apps-list visit or GarbageCollect until the cause is
understood.

The owner supplied a five-second video (`IMG_1715.MOV`) of moving Home focus
between EvoColor and TI-BASIC. The selected icon appears steady cyan. When
TI-BASIC is selected, sampled frames still show the EvoColor diamond cyan;
the owner reports intermittent muted-blue flashes. Static emulator screenshots
therefore overstate the idle-state result on physical hardware.
After the automatic RAM clear, the owner ran the existing read-only
`ArchiveLayout.py`. It returned `ARCHIVE 42 0 14 16517352`: GC removed the
three retired hooks and left fourteen records. EvoColor and the regular
SmartPad remained visible and opened normally after the RAM clear.

The emulator reproduced the Apps-list RAM clear only when opening the list
from the *live post-GC RAM session*. The old refresh copied the relocated
launcher record over callback 4, replacing its working RAM App-information
callback with a flash pointer. Patching the refresh to restore the RAM
callback produced zero resets in the live Apps-list test after two emulator
GC cycles. This mechanism is inferred from emulator RAM before/after snapshots;
the physical RAM at the moment of its reset was not captured. Evidence:
`.build/gc-physical-exports-j6qlijao/first-app-ram.json`,
`.build/gc-physical-exports-y6e6w8g5/summary.json`.

The icon video prompted a second emulator check: Home redraws from a
landscape drawing buffer, which copied cyan back over the displayed icon.
The revised emulator candidate recolors that source buffer and keeps a RAM
icon palette in sync with focus. Nine post-GC idle samples from 100 to 500 ms
were muted blue. Evidence: `.build/gc-live-hover-7ox_oq9c/summary.json`.
The original calculator still has the earlier flickering version; no physical
icon repair has been installed.

An exact-layout `GCFIXA` replacement is packaged under `deliver/GcFix14/`.
The seven guest Python stages passed on the reconstructed fourteen-record
post-GC emulator Archive. The old hook was retired after four data blocks;
both the retired-hook state and the header-tail state booted without a guest
reset. Programming the four-byte header magic last activated the new hook.
The final build cold-booted, opened EvoColor, regular SmartPad, and the Apps
list. Two later emulator GC cycles preserved active records and signed images;
the Apps list opened in the live RAM session after each. Nine idle-icon
screenshots after the first cycle remained muted blue. Six stale-layout and
out-of-order installer controls changed no flash bytes and returned
`NATIVE 46`. Evidence: `.build/gc-fix14-38k7kp0y/summary.json`,
`.build/gc-physical-exports-xm52m6fu/summary.json`,
`.build/gc-live-hover-91f6r90t/summary.json`, and
`.build/gc-fix14-guards-bu5r7bd8/summary.json`.
The owner then ran the full 4,140-byte read-only span probe and got
`ARCHIVE 42 0 14 16517352`. The read-only old-record probe returned
`GCOLD 42 0xc531fdea`, **not** the emulator fixture's `0xbc55a030`.
`GcFixBase14.py` then returned data/header fingerprints `0x287823ea` and
`0x47ced16d`, both different from the reconstructed fixture. The read-only
`GcFixHeader14.py` showed `GCIDENT 42 0xe7833001 ...` at the assumed
`0x00fc1914` header address. This is not the `2TE#` Archive magic, so the
physical record order differs from the reconstruction; `GCOLD` hashed the
wrong span. This is a hard stop for the current `GF` stages. The next
read-only `GcFind14.py` scan returned `GCFIND 42 14 16522036 4096` and
`GCSTATE 255 16517352`, locating active GCBOOT 544 bytes above the
reconstructed fixture's header. The emulator's reordered-record hypothesis
matches all six physical `GCIDENT`/`GCNAME` words and the old-address 44-byte
fingerprint, but its old-address data hash differs. The physical read-only
`GcActual14.py` returned `GCACTUAL 42 0x352395f6 0x666d743f`, matching the
reordered emulator GCBOOT data and header at `0x00fc1b34`. Neighboring App
headers and the lower AppVar still require a read-only map before rebuilding
the installer. The existing `GF` package targets the old order and is stopped.
The follow-up `GcMap14.py` read-only header probe cleared RAM on hardware
before printing, despite zero-reset emulator trials. It returned to Home with
both Apps visible. The neighboring header fingerprints remain unverified on
hardware; do not rerun that probe or start a `GF` stage based on its emulator
output.
The separate `deliver/GcFixPhysical14/` package targets the scanned GCBOOT
position and guards its full record and three preceding App headers. Its guest
emulator install and one post-install GarbageCollect passed with a deliberately
altered lower AppVar data byte; all 14 active records, signed images, Apps,
Apps list, and selected/idle icon behavior survived. This is emulator evidence,
not a physical GC fix. The physical `PF0.py` stage returned `NATIVE 42` after
a fresh `ARCHIVE 42 0 14 16517352` erased-span check. The active old GCBOOT
data/header hashes still matched afterward. The owner reported the two App
tiles missing around an accidental off/on, so PF1 and later stages are held
pending a Home-state check. No GCFIXA activation stage has run on hardware.
The owner confirmed both tiles absent on Home. `APPSTATE.py` then read
`HEADERS 42 4294967295 4294967295`,
`APPS 42 538183168 538247232 15 0`, and
`VECTOR 42 538181632 1069894`. The RAM launcher slots and relocated vector
are present, but the Home source count is 15 rather than the earlier observed
17. Exiting Python with `2nd` + `quit` then cleared RAM. It returned to Home
normally and both App tiles reappeared. A guest emulator trial of the same
PF0 stage exited Python through the quit confirmation with zero resets and
Home source count 17. The hardware's transient count 15 and exit clear remain
unexplained; PF1 and later stages were held pending a staged-byte check.
The subsequent read-only `Pf0Status14.py` returned `PFZERO 42 1 255`,
confirming the first staged block and active old hook.
Hardware PF1 returned `NATIVE 42`.
Hardware PF2 returned `NATIVE 42`.
Hardware PF3 cleared RAM during execution before printing `NATIVE`. Both
Apps remained visible and functional.
The read-only result was `PFTHREE 42 0 255`, so PF3 wrote no fourth-block
bytes before the RAM clear. A single PF3 retry returned `NATIVE 42`.
Hardware PFR returned `NATIVE 42`; the old GCBOOT is retired. The owner is keeping the
calculator on and avoiding Reset RAM/GC while those header stages finish.
Hardware PFT returned `NATIVE 42`, writing the new header tail while its
four-byte magic remains erased until PFH.
Hardware PFH returned `NATIVE 42`, activating GCFIXA.
The read-only physical-order postflight returned
`GCFIX 42 OK 0x13123db4 0 255`. `ArchiveLayout.py` then returned
`ARCHIVE 42 5 12 16522036`. That diagnostic deliberately stops at the first
retired header, which is the old GCBOOT at `16522036`; the final installed
emulator copy printed the exact same line without a reset or flash change.
The initial expected `ARCHIVE 42 0 15 16513212` was an incorrect expectation
for this diagnostic. The subsequent Home, Apps-list, and GC observations are
summarized at the top of this file.

## Original unsigned App candidate awaiting hardware validation

The original-code `deliver/EvoColorCandidate10.py` is prepared for the earlier
`ARCHIVE 42 0 10 16531352` layout. Its SHA-256 is
`3f64b9b7fb88368771c23be2b007330ba9d74aa8e9954829db9432171e20aaf0`.
A matching synthetic ten-record emulator trial installed and launched EvoColor,
responded to Up, returned Home with `Y=`, reopened, and survived guest
`Reset RAM`. A repeated install returned `NATIVE 46` without changing Archive.
Evidence is under ignored `.build/hardware-layout-candidate-io0sar44/`.

The calculator still has the corrected SmartPad records. This EvoColor
candidate has **not** been transferred or run on hardware. It is valid for a
future physical trial only after the current App is retired, Archive is
compacted, and fresh read-only diagnostics reconfirm the exact layout and
erased target span. The synthetic records match the reported count and free
address, not the calculator's complete Archive contents.
