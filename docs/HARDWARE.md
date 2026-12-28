# TI-84 Evo hardware observations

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
