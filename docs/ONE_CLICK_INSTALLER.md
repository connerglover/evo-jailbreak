# One-click installer target

This is part of the active SDK goal. It is a design target, not a calculator-ready installer.

The [one-use Reset RAM guest prototype](V7_E_RESET_ONCE.md) consumes an
Archive marker before requesting the OS reset. A later
[transferable guest hook](V7_PROMPT_TRANSFERABLE_GUEST.md) dismisses the reset
prompt. A separate RAM-only guest probe queues Home input once and opens the
App without a key. A foreground guest carrier records durable completion and
stops automatic prompt dismissal after GarbageCollect. A
[host-seeded guest trial](V7_AUTO_EVOP_BOOT_GUEST.md) joined the boot queue and
foreground callback: Reset RAM opened the archived carrier without a key and
completed its marker. A later [single-stage trial](V7_SINGLE_STAGE_RESUME_GUEST.md)
also resumed one manifest-bound GD data block in that foreground carrier,
including with the hook installed through guarded guest stages;
GarbageCollect discarded an unfinished prefix, after which the carrier
restarted at the new free position. The multi-stage installer and hardware
path remain open.

A newer [single-entry checkpoint](COMBINED_JOURNAL_SINGLE_ENTRY.md) combines
one guarded data stage and its journal update in one native call. The
[two-stage emulator control](COMBINED_JOURNAL_TWO_ENTRIES.md) advanced
progress from 0 to 2 on one flash image, including interrupted-write resume
and refusal checks. It still ran two separate host-driven programs; automatic
calculator-side sequencing remains open.
An [Archive import control](ARCHIVED_MODULE_IMPORT_CONTROL.md) ran two modules
in order, but also ran a same-size altered module. Guest-side module integrity
checks are required before this route can execute installer stages.
A [native preflight control](ARCHIVE_NATIVE_PREFLIGHT_CONTROL.md) checked two
small archived modules byte-for-byte and refused either alteration before
import.
A [SHA-256 preflight control](ARCHIVE_SHA256_PREFLIGHT_CONTROL.md) now checks
two installer-sized module records before import and refuses either altered
body. Full integration must also reject duplicate names and validate the
Archive chain so import cannot resolve a different record.
The [full-size import control](ARCHIVED_MODULE_IMPORT_CONTROL.md) then found
that archived native stage programs reach `LAYOUT MISMATCH` before writing,
even when imported without the SHA preflight. That loader route remains blocked.
A [raw Archive loader control](RAW_COMBINED_TWO_STAGE_CONTROL.md) avoids that
Python import path: the emulator SHA-checked two carrier records, ran real
guarded stages 0 and 1, and advanced journal progress to 2 with exact flash
changes and zero resets. It uses host-seeded carriers and does not yet resume
after Reset RAM or cover the full stage sequence.
A [three-carrier control](RAW_COMBINED_THREE_STAGE_CONTROL.md) advanced the
same journal through stages 0–2 with exact flash changes and no resets.
This remains a host-seeded emulator checkpoint; the first-Home controller and
full sequence are still open.
A [first-Home three-stage control](FIRST_HOME_RAW_THREE_CONTROL.md) now resumes
the host-seeded carriers from journal progress 0, 1, 2, or a torn token on a
cold boot. Its manifest is unsigned, and the fixture is pre-GarbageCollect.
That fixture tested Reset RAM only after completion.
A [same-flash pending-reset control](PENDING_FIRST_HOME_RESET_CONTROL.md) now
passes for progress 1 and a torn token in the emulator. It uses debugger RAM
deferral to create the test state; guest installation and hardware remain open.
The matching [pending-GarbageCollect control](PENDING_FIRST_HOME_GC_REFUSAL.md)
preserved active records and signed images, then refused to resume after the
journal moved. Recovery across GarbageCollect during an unfinished install
still needs relocatable stages and a location-independent journal binding.
The [host Archive scan](ARCHIVE_HOST_SCAN_CAPACITY.md) now accepts more than
64 records; guest scanners and the full carrier sequence need separate checks.
The [compact raw-stage checkpoint](FIRST_HOME_RAW_CAPACITY_CHECKPOINT.md)
keeps a 67-header stage-0 payload below the validated 4 KiB scratch bound and
passes the four-stage guest regression. Its 41-carrier controller and stage
measurements are compile-only; the host size fixture cannot boot because its
callback is erased. A separate 67-small-record fixture booted, while its USB
send returned `BZ` before the compact stage could run. Full-stage guest
execution and transport remain open.

## Intended flow

1. Transfer bounded installer stages as archived Python files and one launcher. A type-15 archived script is already importable in the emulator; type-18 `.8mp2` modules remain an option to evaluate.
2. Have the launcher identify the OS and live Archive layout, then check each stage's expected input, execute it, and read back its result before advancing. Stop on any mismatch.
3. Record an append-only installation checkpoint in Archive before requesting the OS's **Reset RAM** operation. The checkpoint must identify the intended next stage and allow an interrupted stage to be checked and resumed safely.
4. Have a small ASM boot hook inspect that checkpoint after the reset and continue or reopen the archived launcher. A Python program in RAM cannot resume itself after Reset RAM deletes it.
5. Verify the final App, icon states, Apps list, and GarbageCollect behavior, then mark the checkpoint complete.

## Remaining work

- Turn the emulator's package-input and artifact index into a transferable package guarded for the physical calculator's current layout. The generated checkpoint is not a hardware deployment credential.
- Extend the guest-installed boot hook's one-stage automatic resume to the full stage sequence and completion record. The current integrated test arms its one-use marker on a disposable host copy before Reset RAM.
- Cover interruptions at every data and commit write boundary, and confirm that module cleanup keeps enough free RAM across the full sequence.
- Build a package guarded for the calculator's current OS and Archive contents. Verify its preflight and backups before any hardware installation.

### Inline controller transfer control

`tools/probe_combined_journal_inline_controller_failure.py` builds one RAM
program containing the first guarded GCFIXC data stage and its EVJOUR v2 slot
writer. Its 21,038-byte source transferred to a disposable OS 7.1 emulator
guest, but running it triggered a guest reset with an undefined instruction at
`0x20140824` before either stage wrote Archive. The validator requires the
entire persistent flash region and signed images to remain byte-identical to
the guest-created journal baseline, and requires journal progress to stay at
zero. The earlier 40,445-byte two-stage version timed out during transfer.

This rules out the tested inline Python payload layout as an installer carrier.
The smaller single-entry native payload passed two guarded stages in the
emulator. It still needs guest-side stage selection, per-stage readback, memory
cleanup, and a complete interruption sweep before the sequence can be called
one-click. These results do not describe calculator hardware behavior.

Intentional RAM exhaustion is not the reset mechanism. It has cleared RAM during transfer and run failures, but its timing is uncontrolled and could interrupt a flash write.

## Archived stage import control

On disposable stock emulator flash, a type-15 Python script sent directly to
Archive with `--archive` was importable by a RAM launcher: it printed
`IMPORT 42` without a guest reset. This does not require a compiled type-18
`.8mp2` module for the basic stage-loader pattern; type-18 transfer remains
untested. `tools/probe_archived_import.py` reproduces the result.

`tools/probe_archived_stage_cleanup.py` then imported two archived scripts in
sequence, each allocating a 4,096-byte RAM block. The launcher deleted each
module's local reference and `sys.modules` entry, then called `gc.collect()`.
Its `gc.mem_free()` readings were `162624` before import, `158352` while each
module was loaded, and `162592` after each cleanup. There were zero guest
resets and no Archive or signed-image changes during execution. The remaining
32-byte difference means memory recovery is close in this control, not proven
for the larger native installer stages or for hardware.

Archived stage files themselves consume Archive records. The current physical
installer's fixed free-header and target addresses would therefore fail its
guards if these modules were transferred first. A one-click installer still
needs a layout-relative target calculation and guards generated for the
post-transfer record chain; these controls only establish import and cleanup.

`payload/archive_chain_probe.S` and `tools/build_archive_chain_probe.py` now
provide the first read-only layout primitive. The generated
`deliver/ArchiveChain.py` follows up to 64 active or retired Archive headers,
checks the pinned OS, and reports physical count, active count, and the current
free header. A build-time span option also verifies erased bytes below that
header. On disposable emulator flash it returned `ARCHCHAIN 42 0 2 2 16776948`
after two archived stage transfers, `ARCHCHAIN 42 0 15 14 16513212` with the
retired GCBOOT still present, and `ARCHCHAIN 42 0 14 14 16517352` after guest
GarbageCollect. A host-side walk agreed in all three cases. A 4,140-byte
erased-span control returned status `0`; placing one occupied byte in that
span returned status `4`. The guest made no reset or flash change in these
controls (`tools/validate_archive_chain.py`). This probe has not run on
hardware, and its output is a prerequisite for future dynamic stage guards,
not a writer or an installer by itself.

An emulator-only follow-up (`payload/archive_dynamic_write_probe.S`) reused
the bounded active/retired scan to write a four-byte `EVDY` marker at
`free_header - 128`. Before writing it checks a 4,140-byte erased span. On
three different Archive layouts, the first run changed only those four Archive
bytes and reported status `0`; a retry detected the
completed marker, reported status `1`, and left Archive and signed images
unchanged. Controls with an occupied marker byte, an occupied byte deeper in
the span, and a valid marker alongside a separate corrupted byte all reported
status `4` and made no Archive or signed-image change. The retry checks the
rest of its reserved span before reporting complete.
`tools/validate_dynamic_archive_write.py` reproduces all nine emulator runs.
This is a layout-relative write primitive,
still limited to a marker on disposable emulator flash. It does not yet
validate an App payload, install a checkpoint, or establish hardware behavior.

## Checkpoint format control

`tools/archive_python_record.py` now constructs an Archive Python record from
source bytes; it matched two OS-created archived scripts byte for byte.
`tools/install_checkpoint.py` defines a comment-only `EVCKP1` record with a
full manifest SHA-256, next-stage number, sequence number, and CRC-32 over
those fields. The source is padded to a word boundary after CRLF conversion.
A host control round-tripped its fields and rejected a changed stage number.

On disposable stock emulator flash, two uniquely named checkpoint scripts
(`EVCKPA` and `EVCKPB`) were transferred to Archive. Their stored 124-byte
data and 44-byte headers matched the host encoding exactly; both decoded,
appeared in the cold-boot file directory, and survived guest GarbageCollect
and another cold boot with signed images unchanged
(`tools/validate_install_checkpoint_guest.py`). This establishes the record
format and persistence when transferred over guest USB.

An emulator-only calculator-side append writer now finds the free header after
up to 64 active or retired records and writes the exact `EVCKPA` record in
data, header-tail, then magic order. On three disposable Archive layouts, it
changed only the 124-byte data and 44-byte header, returned `CHECKPOINT 42`,
and a retry returned `CHECKPOINT 43` without changing flash. Forced stops
after data and header tail returned `50` and `51`; the full writer resumed
both to the same record. Two occupied-byte controls returned `45` without
changing Archive or signed images. `tools/validate_checkpoint_append.py`
reproduces these 12 emulator runs; evidence is in
`.build/checkpoint-append-kz2t15yh/`. The payload under
`payload/archive_checkpoint_append.c.in` remains an emulator-only research
writer and must not be transferred to hardware. Its builder now accepts a
checkpoint name, full manifest SHA-256, stage, and sequence. A second
disposable emulator sequence appended `EVCKPA`, `EVCKPB`, and a two-letter
`EA` checkpoint, then retried each. All three survived a cold boot and were
listed by the guest directory; signed images and the other Archive bytes were
unchanged (`tools/validate_checkpoint_sequence.py`,
`.build/checkpoint-sequence-p2wtevoc/`). This uncovered and fixed a host
Archive-header error: the name field is twice the character count, not a
constant 12. A guest-created `EA` record now matches the host encoder byte
for byte (`tools/probe_short_checkpoint_name.py`).

`tools/archive_checkpoint_scan.py` supplies a host-side recovery oracle: it
follows active and retired records, validates checkpoint source and CRC, and
selects the highest sequence for an expected manifest. A retired newest
record fell back to the prior sequence; corrupt source, a different manifest,
and duplicate sequence were rejected (`tools/validate_checkpoint_scan.py`).
Calculator-side checkpoint recovery, a safe boot handoff after Reset RAM, and
integration with guarded App stages remain open.

A read-only native selector is now available for emulator trials in
`payload/archive_checkpoint_select.c.in`. It checks the pinned OS, Archive
chain, checkpoint format, full expected manifest, and CRC before returning the
highest sequence. Across seven disposable emulator controls it returned
`CHECKSCAN 42 9 25` for the newest record, `42 8 24` after retirement,
`43` when none existed, `45` for a duplicate sequence, `48` for a changed
manifest or digest, and `49` for a bad CRC. It made no guest reset or flash
change (`tools/validate_checkpoint_select.py`,
`.build/checkpoint-select-2nj3fd_d/`). This is a Python-invoked research
probe. The later GCFIXC experiment below calls a copied selector during boot;
it still needs to resume the archived installer after Reset RAM. None of
these selector experiments has run on hardware.

The same append writer and selector now coexist with a guest-installed
GCFIXB App hook on disposable emulator flash. The writer added exactly one
`EVCKPA` Archive record. EvoColor, SmartPad, and the Apps list still worked
after a cold boot. The selector printed `CHECKSCAN 42 7 23` with no flash
change (`tools/validate_checkpoint_gcfixb.py`,
`.build/checkpoint-gcfixb-cbohux91/`). Guest GarbageCollect then preserved
all 15 active records and both Apps, and the selector still printed the same
checkpoint afterward (`tools/validate_checkpoint_gcfixb_select.py`,
`.build/checkpoint-gcfixb-select-lyjen442/`). This proves coexistence and
read-only recovery after Archive compaction in the emulator; it does not yet
run the selector at boot or resume an installer after Reset RAM.

An isolated **host-created emulator fixture** now demonstrates the first
boot handoff. `tools/probe_checkpoint_boot_handoff.py` builds a 6,144-byte
GCFIXC record whose boot hook copies the 1,000-byte selector into RAM and
stores its tagged result at `0x20140658`. Cold boot produced `0x00000057`
without a checkpoint and `0x02002e0f` for stage 7, sequence 23 with one;
both fixtures still opened EvoColor and SmartPad
(`.build/checkpoint-boot-handoff-yy5uxaca/`). Guest GarbageCollect preserved
the active payloads and signed images, and the boot result still held after
a fresh boot; both Apps and the Apps list opened
(`tools/validate_checkpoint_boot_gc.py`,
`.build/checkpoint-boot-gc-f7hmc7ih/`). This first GCFIXC fixture was inserted
by the host into disposable emulator flash. The hardware GCFIXB package does
not include the checkpoint selector.
The same host-created fixture also completed the OS Reset RAM menu sequence
in the emulator. The RAM program was removed, the boot result at
`0x20140658` was restored to `0x02002e0f`, both Apps reopened, and Archive
plus signed images stayed unchanged (`.build/gc-sdk-reset-ufq5o58r/`). This
establishes checkpoint **selection** after RAM reset in that synthetic fixture,
not an automatic installer restart or physical behavior.
The deferred Python status request was also tried against a disposable copy
of this GCFIXC fixture (`.build/deferred-reset-5738x22m/`). It displayed
`RAM Cleared` and removed the temporary Python program. The emulator reported
one system reset, then restored checkpoint tag `0x02002e0f` and returned Home.
Both Apps and the Apps list opened afterward; Archive and signed images stayed
byte-identical (`tools/validate_deferred_checkpoint_recovery.py`,
`.build/deferred-checkpoint-recovery-43_zbvnt/`). A system reset during the
request did not prevent recovery in this fixture. The boot hook still does
not automatically restart Python at the saved stage.

`tools/build_gc_checkpoint_upgrade.py` now generates 27 guarded guest stages
for the pinned 17-record emulator fixture: 24 short data writes, retirement
of GCFIXB, then the header tail and magic. `tools/validate_gc_checkpoint_upgrade.py`
ran every stage through guest Python. The resulting Archive matched the
host-created GCFIXC fixture byte for byte, and cold boot selected the stage 7,
sequence 23 checkpoint (`.build/gc-checkpoint-guest-h39c1wf1/`). Six negative
guard controls left Archive unchanged, while a ready retirement changed only
the old status byte (`.build/gc-checkpoint-guards-ob0zl4ho/`). From that
guest-installed image, GarbageCollect preserved active payloads and the
checkpoint, and the Apps list opened (`.build/checkpoint-boot-gc-whxm_kem/`).
The deferred request again produced one system reset, restored the checkpoint,
and opened both Apps and the Apps list afterward
(`.build/deferred-checkpoint-recovery-d4k6nbfg/`). All of this is emulator
evidence; the package is tied to a synthetic layout and is not a hardware
installer or automatic resume path.

The data phase now has a layout-relative emulator prototype.
`tools/build_dynamic_gc_stage.py` makes 256-byte native payload modules that
scan the live Archive chain, verify the old hook and checkpoint records, find
the current free header, check the staged prefix and untouched suffix, then
write and read back only their block. The archive module holds payload bytes;
the vulnerable native trampoline stays in a small RAM launcher. Importing the
trampoline itself from Archive produced `LAYOUT MISMATCH`, so that arrangement
was rejected. A single archived stage wrote its block, retried without flash
change, and refused occupied-target and altered-hook controls
(`.build/dynamic-gc-stage-ejolvp8v/`). Two archived modules also completed in
one RAM session when the previous payload was released only after the entry
pointer moved to the next payload (`.build/dynamic-gc-sequence-uncyf4cq/`).
`tools/validate_dynamic_gc_full_data.py` then transferred all 24 data modules
and one archived controller before running a 1,337-byte RAM launcher once.
It printed `DONE 24`; the 6,144 staged bytes matched GCFIXC exactly, the
remaining Archive and signed images stayed unchanged, and the old GCFIXB hook
remained active (`.build/dynamic-gc-full-data-zmfiro9_/`). This completes only
the data phase in a disposable emulator layout.

`tools/build_dynamic_gc_finalize.py` now builds a separate layout-relative
commit payload. It verifies the complete 6,144-byte data image and current
checkpoint, retires GCFIXB, writes the new header tail, then activates its
magic. Normal completion, forced stops after retirement or the tail, and an
idempotent retry all reached the same Archive image with only the intended
status and header bytes changed (`tools/validate_dynamic_gc_finalize.py`,
`.build/dynamic-gc-finalize-0lf2d9zn/`). Four controls with damaged staged
data, checkpoint, target header, or old hook refused to write and left Archive
and signed images unchanged. The completed image cold-booted, opened both
Apps and the Apps list, and survived guest GarbageCollect with its checkpoint
(`.build/checkpoint-boot-gc-hhq8c806/`).

An archived `DYFIN` module then joined the 24 data modules and controller.
One 1,337-byte RAM launcher ran all 25 payloads, printed `DONE 25`, and
activated GCFIXC (`.build/dynamic-gc-full-boot-bjcytv0a/`). Adding an archived
`DYRESET` payload made the same launcher request deferred Reset RAM as its
last step. A clean replay from the checkpointed GCFIXB fixture transferred
all 27 archived modules first, ran the launcher once, and reached the
`RAM Cleared` screen with one system reset. GCFIXC was active, the checkpoint
tag returned as `0x02002e0f`, the RAM launcher disappeared, and Enter returned
Home (`tools/probe_dynamic_gc_one_run_reset.py`,
`.build/dynamic-gc-one-reset-o07yhs83/`). A direct follow-up on that clean
one-run output passed guest GarbageCollect, cold boot, both Apps, the Apps
list, checkpoint selection, and signed-image and active-payload comparisons
(`tools/validate_checkpoint_boot_gc.py`, `.build/checkpoint-boot-gc-uida0531/`).

The original control above starts with an installed EVCKPA checkpoint. A
separate `--self-provision` run starts with GCFIXB and **no checkpoint**. Its
archived `DYCKP` module appends EVCKPA before the data and finalize modules,
then the launcher requests Reset RAM. The disposable emulator trial transferred
28 archived modules, made one system reset, restored checkpoint tag
`0x02002e0f`, and left GCFIXC active
(`tools/probe_dynamic_gc_one_run_reset.py`,
`.build/dynamic-gc-one-reset-2yw0a9nk/`). A completed-install relaunch
printed `ALREADY 25` without a second reset or Archive and signed-image change
(`tools/validate_dynamic_gc_self_provision_relaunch.py`,
`.build/dynamic-gc-relaunch-z6m4dq3c/`).

The guarded checkpoint writer was also tested at its data and header-tail
interruption points. Both resumed to the exact record; an exact retry made no
flash change. Missing GCFIXB, an occupied GCFIXC target, and a changed App
header each refused before writing
(`tools/validate_self_provision_checkpoint.py`,
`.build/self-provision-checkpoint-78fohc93/`). These are emulator fixtures.
The self-provisioning path now derives its checkpoint digest from a canonical
package input index: the pinned OS bundle, the exact old GCFIXB record, the
installer's ordered stage configuration, and the source/templates used to
build the modules. `tools/dynamic_gc_package_manifest.py` also indexes the
exact SHA-256 of each of the 28 emitted archived modules and rechecks the
source index and files before each transfer. It excludes generated module
bytes from the checkpoint digest because the GCFIXC boot record embeds that
digest and the modules embed GCFIXC; hashing both directly would be circular.
The artifact index detects changes to those emitted bytes. A separate control
rejects a changed source, old hook, module, and missing module entry
(`tools/validate_dynamic_gc_package_manifest.py`). The boot hook does not
automatically restart an interrupted installer, and no module in this trial
is approved for hardware transfer.

The final disposable guest replay used package digest
`ac2f38b5434e78946cbb8b362bf2f1394e0ef3dcc74c1649019e7775aa911627`.
It transferred 28 indexed modules, installed EVCKPA and GCFIXC, requested one
Reset RAM, and restored checkpoint tag `0x02002e0f`
(`.build/dynamic-gc-one-reset-annj33g8/`). Running its completed launcher
again printed `ALREADY 25`, made no second reset, and left Archive and signed
images unchanged (`.build/dynamic-gc-relaunch-poyam3qq/`). The legacy
preinstalled-checkpoint first-stage emulator control also passed its write,
retry, occupied-target, and changed-old-hook cases
(`.build/dynamic-gc-stage-p3gifxgu/`). The package index detects accidental
drift; it does not authenticate files against a malicious host.

`tools/validate_checkpoint_boot_gc.py` now accepts that verified
`package-manifest.json`. On the package-derived output, guest GarbageCollect
preserved all 28 indexed archived modules, active payloads, signed images,
and checkpoint selection. A changed DYSTG0 source was refused before boot.
A fresh
boot opened both Apps and the Apps list; the boot tag remained `0x02002e0f`
(`.build/checkpoint-boot-gc-_yi0vh89/`). Its legacy fixed-manifest mode also
passed (`.build/checkpoint-boot-gc-_prhte2f/`). These checks start from a
completed installation and do not prove recovery from a mid-write GC.

The first package-derived replay appended EVCKPA but stopped at data stage 0
with `STOP 0 45`. That exposed a fixture checkpoint FNV still embedded in the
data and finalizer templates. Those guards now use the emitted checkpoint's
FNV. `tools/validate_dynamic_gc_checkpoint_fingerprint.py` confirms both the
legacy fixture value (`0xa005e482`) and a distinct generated value in compiled
stage and finalizer sources. The failed replay made no GCFIXC data write
(`.build/dynamic-gc-one-reset-4clq58vf/`).

The package-bound DYRESET module now scans the live Archive chain before
requesting deferred Reset RAM. It requires the exact EVCKPA checkpoint, active
GCFIXC record, and retired GCFIXB record. It returns `43` when GCFIXC has
already booted and selected that checkpoint. On the disposable guest, the
new 28-module package performed one reset and restored tag `0x02002e0f`
(`.build/dynamic-gc-one-reset-oqjv9nbt/`, package digest
`7184faa69cfa9e78efcfa458a631fa9dba98d5be85b7a702ee8f3cde2337908a`).
A second launch printed `DONE 25` and `ALREADY 25`, made no reset, and left
Archive and signed images unchanged
(`.build/dynamic-gc-relaunch-z_tvhb5j/`). A read-only version of the guard
returned `NATIVE 43` on intact installed records and `NATIVE 45` after three
separate record changes, with no protected flash change
(`tools/validate_dynamic_gc_reset_guard.py`,
`.build/dynamic-gc-reset-guard-d_xg0ylx/`). A debugger-only trial cleared
the boot-selected RAM marker in an otherwise completed guest state; the same
launcher then requested one reset and restored the tag without changing
Archive or signed images (`tools/validate_dynamic_gc_pre_reset_resume.py`,
`.build/dynamic-gc-pre-reset-y068di8k/`). That RAM edit is a synthetic branch
test, not an observed interruption after a flash commit.

A separate self-provisioning replay paused after data stage 11. The staged
checkpoint and first 12 blocks stayed in Archive, a damaged next-block copy
refused without a flash change, and a fresh RAM launcher completed the other
blocks and requested one Reset RAM. Its final Archive and signed-image region
matched the uninterrupted guarded run byte for byte
(`.build/dynamic-gc-one-reset-08931wzk/`). This is manual launcher resume
on disposable emulator flash; it does not imply boot-time auto-launch.

The archived launcher still does not start automatically after Reset RAM. The
guest's Python File Manager did not list archived installer scripts after cold
boot, and the existing first-Home recovery experiments restored a controller
without invoking its Python `run(...)` function. Automatic boot continuation
needs a resident native dispatcher or an OS-validated script launch handoff;
this package currently needs manual relaunch after an interrupted reset.

The archived controller now checks the final record before running data stages.
Each exact completed block can be revisited even if later blocks exist; an
incomplete block still requires the rest of its target to be erased. A
deliberate emulator stop after data stage 11 printed `PAUSED 11`. Transferring
and running a second small RAM launcher completed the remaining stages,
requested Reset RAM, and restored the same checkpoint tag. The resulting
flash passed guest GarbageCollect, cold boot, both Apps, and the Apps list
(`.build/dynamic-gc-one-reset-cs0du82e/`,
`.build/checkpoint-boot-gc-4b3kuymn/`). This proves manual rerun after an
interrupted data stage in that fixture; it does not yet make the boot hook
launch the installer automatically after a reset during installation.
In a separate paused copy, a damaged byte in the next unwritten block made
the resumed launcher print `STOP 12 45`; Archive and signed images stayed
unchanged (`.build/dynamic-gc-one-reset-1oedglj2/`).
The same controller also completed an uninterrupted fresh run
(`.build/dynamic-gc-one-reset-dnv_w1sw/`). The two runs produced identical
Archive and signed-image bytes. Rerunning the controller after installation
requested Reset RAM while leaving those bytes unchanged and restored the
checkpoint tag (`tools/validate_dynamic_gc_completed_resume.py`,
`.build/dynamic-gc-completed-retry-p4ebcq2u/`).

A closer interruption control used the OS Reset RAM menu while only the first
12 data blocks were staged. The old GCFIXB hook and Apps returned, and Archive
and signed images stayed unchanged (`tools/validate_gc_sdk_reset.py`,
`.build/gc-sdk-reset-qvucw5c6/`). Transferring a fresh RAM launcher afterward
finished the installation and produced exactly the same Archive and signed
images as the uninterrupted control, then restored the checkpoint tag on its
final reset (`tools/validate_dynamic_gc_post_reset_resume.py`,
`.build/dynamic-gc-post-reset-f6_w0dc9/`). Relaunch was manual in the emulator;
automatic boot-time continuation is still required for one-click recovery.

The archived modules are importable once Python is running, but are not
directly selectable as programs after a cold boot. A read-only control opened
Python File Manager with the paused installer flash and showed `No programs
found` despite the active archived `DYCTRL` record. Archive and signed images
did not change (`tools/probe_archive_python_file_manager.py`,
`.build/archive-python-filemanager-hdpgz4op/`). The automatic path therefore
needs to restore a runnable RAM launcher or execute recovery natively from a
persistent App or boot callback.

An emulator Memory Management trace narrows the restore route. Moving an
archived `EVMOD` Python variable into RAM reached OS function `0x0044ddf8`
with `r0 = 0x2017dbd4` (a RAM list of variable handles) and `r1 = 0`. The OS
later called flash writer `0x001038a8` with the record status address
`0x00ffffd8` and a four-byte write. The Archive status changed from 255 to 0;
a RAM Python record containing `EVMOD` and its source appeared at
`0x20101c00`, and File Manager then listed it. These addresses are from one
disposable emulator layout, reproduced by
`tools/probe_archive_restore_route.py` under
`.build/archive-restore-route-0blh_qt_/`; the instruction trace is in
`.build/archive-move-route-trace.txt`.
The function's input is a live variable-manager object, so this trace is not
yet a safe callable restore API for the early boot hook.
A read-only native guard built from `payload/archive_restore_api_probe.c`
returned `NATIVE 46` when run inside Python: the Archive header still matched,
but the candidate list entry from the Home state had changed. A fixed RAM
address and index cannot be reused across App transitions. The probe never
called the restore function or wrote flash.

`payload/archive_restore_named.c` now resolves that variable-manager object by
the archived Python variable's name instead of retaining its address. In three
disposable OS 7.1.0.4421 emulator layouts, including a GCFIXB plus EVCKPA
checkpoint fixture, it restored `EVMOD` to RAM and retired only EVMOD's single
Archive status byte. The two-variable fixture left the other archived variable
active; the checkpoint fixture still selected stage 7, sequence 23. Wrong-name,
wrong-OS-word, and already-retired controls returned `NATIVE 45`, `NATIVE 44`,
and `NATIVE 45` without changing Archive. All six guest runs had zero resets.
`tools/validate_archive_restore_named.py` reproduces the result; evidence is
under `.build/archive-restore-named-027evjmk/`. The source scans the live RAM
manager structure and calls an internal OS function. These are emulator-only
results and do not establish a hardware-safe API or automatic invocation after
boot. The installer still needs a persistent hook that decides when and how to
restore and launch its archived controller.

The same name lookup restored the real archived `DYCTRL` controller on a paused
installer fixture. It printed `NATIVE 42`, changed only DYCTRL's Archive status
byte at `0x00fa430c`, and the USB directory then listed DYCTRL in RAM
(`tools/validate_archive_restore_controller.py`,
`.build/archive-restore-controller-97tdcfju/`). This is a callable recovery
primitive once Python is running, not an automatic restart.

A separate **host-patched emulator fixture** extended the completed GCFIXC
record by 512 bytes and called that restore primitive from EvoColor's icon
provider. Before the fifth row was shown, the first Home screen left Archive
unchanged. After navigating to EvoColor's row, the provider returned the icon
normally and restored DYCTRL to RAM. Exactly its status byte changed, the
callback returned tagged success `0x55`, and checkpoint tag `0x02002e0f`
remained selected (`tools/probe_late_home_restore.py`,
`.build/late-home-restore-0zjmbgcx/`). A read-only scan of the first Home state
found DYCTRL's live variable-manager metadata and handle even before that
navigation (`tools/probe_home_variable_manager.py`). Thus the variable manager
is ready by the initial Home screen, but EvoColor's fifth-row icon callback is
lazy and cannot itself provide automatic first-Home recovery. This experiment
used a host-edited Archive record and has not been installed by the calculator
or exercised on hardware. The next boot callback must run in a safe OS task
context without requiring Home navigation; executing the OS restore inside
SysTick has not been validated.

A direct restore call from SysTick was tested separately and is unsuitable: the
emulator stopped on a blank Home screen with a one-shot marker still set to 1,
no DYCTRL status change, and no completed USB directory response. The guest did
not request a reset, but the OS call did not return within 700 million cycles
(`tools/probe_tick_restore.py`, `.build/tick-restore-nzl8062p/`). The timer may
install a callback pointer; it must not itself call this OS restore routine.

The next emulator experiment moved that handoff to the **first Home tile's
normal callback**, which runs without navigating to EvoColor's fifth row. A
host-extended GCFIXB record copied its restore and wrapper code into RAM,
selected the existing manifest-bound EVCKPA checkpoint, and let SysTick replace
the first tile's icon callback with a wrapper that forwards to the original.
On an interrupted GCFIXC data-stage fixture, the initial Home screen remained
pixel-identical to its control, DYCTRL appeared in the RAM directory, the
checkpoint tag stayed `0x02002e0f`, and only DYCTRL's status byte changed. No
guest reset occurred. The same result survived a second Home focus change.
A retired checkpoint returned tag 87, and a corrupted checkpoint returned tag
97; both controls left DYCTRL archived and made no flash changes. The RAM-copy
trial and one corrupted-checkpoint control are under
`.build/first-tile-restore-2x3wzttc/` and
`.build/first-tile-restore-udhfbd_l/`; the checkpointed flash-callback
controls are under `.build/first-tile-restore-c11wy4sj/`,
`.build/first-tile-restore-5fepenws/`, and
`.build/first-tile-restore-ey4dc_zw/`.
`tools/probe_first_tile_restore.py --paused --ram-copy` reproduces the positive
case. It host-moves Archive records to make room for recovery code. That
relocation is an emulator fixture operation, not a calculator installer.

The first-Home hook **restores** DYCTRL but does not run its `run(...)` function.
Launching the restored DYCTRL from Python File Manager in a separate emulator
trial only defined that function and returned to the shell. The current 24
GCFIXC stage modules also expect a 4,096-byte GCFIXB record and its original
fingerprint; they cannot resume against the host-extended 8,192-byte GCFIXB
fixture. A transferable installer needs a recovery hook installed before stage
transfers, a way to execute the controller or stages from the Home callback,
completion handling for the checkpoint, and fresh interrupted-write and GC
validation. A separate recovery Archive record may preserve the existing
GCFIXB fingerprint while carrying this hook; that design remains untested.

The host Archive scanner now decodes digit tokens in `DYSTG0` through
`DYSTG23` and tolerates trailing zero name tokens in `GCFIXC`. A strict
host-side parser extracts the native `PAYLOAD` literal from all 24 archived
stage records. `tools/validate_archive_stage_payload.py` compared every
decoded payload with its original generated module and rejected malformed
source controls. This establishes a read-only decoding oracle for a future
native recovery runner; it does not execute a stage or resume installation.

The next disposable emulator trial ran a 796-byte native, read-only decoder
against archived `DYSTG0`. It checked the Archive header, active status,
internal Python name and length, encoded byte syntax, and the exact payload
length and FNV fingerprint. The intact record returned `NATIVE 42`; a changed
internal name returned 48, malformed hex returned 50, changed payload data
returned 51, and a retired record returned 46. Each case had zero guest resets
and left Archive and signed images unchanged. Reproduce with
`python tools/validate_archive_stage_native.py`; evidence is under ignored
`.build/stage-native-decode-j_zpe9kb/`. This proves a read-only parser in the
calculator's native execution environment.

An opt-in emulator path now decodes `DYSTG12` into a stack buffer, checks its
fingerprint, and calls it while keeping that stack frame alive. The first
attempt tail-called into the buffer after releasing its frame and stalled;
that path wrote no Archive bytes. The corrected call returned `NATIVE 42` and
wrote exactly the 256-byte stage-12 data block from the completed fixture
(254 bytes differed from erased flash). A matching half-written block resumed
successfully (127 bytes changed), and repeating the completed block returned
success without another flash change. Invalid hex, changed payload bytes, a
retired stage, and an occupied target all refused without changing flash.
All seven corrected emulator cases had zero guest resets and no changes
outside the intended block. `python tools/validate_archive_stage_execute.py`
reproduces them; evidence is under ignored `.build/stage-native-execute-qytvll_i/`.
This is a Python-launched native handoff on a disposable emulator fixture.
At this point in the trial, the Home boot callback was not wired to invoke the
stage. This execution path has not been tested on hardware.

A later host-patched first-Home trial did invoke one stage without opening
Python. The disposable 8,192-byte GCFIXB fixture copied its first-tile wrapper
to RAM. The wrapper checked the selected EVCKPA checkpoint and called an
840-byte runner placed below the Archive free area. The archived DYSTG12 code
was rebuilt for this fixture's GCFIXB length and fingerprint. On cold boot,
the valid case wrote precisely its 256-byte stage block (254 bytes changed),
left the normal Home screenshot intact, and recorded success marker `0x55`.
Corrupted stage bytes produced marker `0x67` with no flash change. A retired
checkpoint produced selector tag `0x57`, left the marker at zero, and made no
flash change. All three cases had zero guest resets; navigating right and back
after the valid write made no additional flash changes and preserved Home.
Reproduce with `python tools/probe_first_tile_stage.py`; evidence is under
ignored `.build/first-tile-stage-zo98g12t/`.

This is still a host-patched emulator fixture. The runner bytes lie outside a
real Archive record, so GarbageCollect may erase or move them. The callback
is hardcoded to stage 12 and replaces the earlier DYCTRL restore in this
experiment. A transferable recovery record, boot-time copy into RAM,
stage selection, controller restoration, finalization, and checkpoint
retirement remain to be implemented and validated before hardware use.

The next disposable fixture extended GCFIXB from 8,192 to 12,288 bytes and
put the 836-byte runner inside that active Archive record. The boot hook copied
it to RAM at `0x20171400` before Home. A matching stage-12 module checked the
stable 8,192-byte boot-record prefix and the new record length, avoiding a
circular fingerprint between the stage and its resident runner. The valid
cold-boot callback again wrote only the stage-12 block; corrupted stage bytes
and a retired checkpoint made no flash changes. Reproduce with
`python tools/probe_resident_first_tile_stage.py`; evidence is under ignored
`.build/resident-first-stage-okav7nkl/`. The fixture is host-relocated and
does not package a calculator-side upgrade.

The OS GarbageCollect trial moved that active boot record from header
`0x00fbf8bc` to `0x00fc1914`. All 40 active records in the retired-checkpoint
case, or 41 in the active-checkpoint case, kept identical payload/header
hashes; signed images were unchanged. A fresh boot copied the same runner to
RAM and returned to the normal Home screenshot. The retired checkpoint made
no callback write. With the checkpoint active, GC had erased all 2,411
non-erased bytes in the **unheaded** 6,144-byte staging area. The stage-12
guard then returned marker `0x5b` without a flash change; Home remained normal.
`python tools/validate_resident_stage_gc.py
.build/resident-first-stage-okav7nkl` and the same command with `--case valid`
reproduce these controls. The resulting evidence is under ignored
`.build/resident-stage-gc-*/`. The recovery controller must detect this lost
staging area and restart from block 0, or keep staged data in active records.
The resident runner's GC survival alone does not make interrupted writes
GC-resumable.

A two-stage emulator runner now decodes and invokes DYSTG0 first. If its
256-byte target was already complete before the callback, it invokes DYSTG12
next; otherwise it stops after DYSTG0's successful write. Both archived stage
modules were rebuilt for the 12,288-byte boot record's stable-prefix guard.
Before GC, the stage-0 check was idempotent and the Home callback wrote the
exact stage-12 block (254 changed bytes). Corrupting either module stopped
with marker `0x67` and no flash change. The 1,016-byte runner fits inside the
active boot record and is copied to RAM on boot. Reproduce with
`python tools/probe_two_stage_restart.py`; evidence is under ignored
`.build/two-stage-restart-rlef2bwa/`.

After an OS GarbageCollect on that disposable fixture, the same 41 active
records were preserved and the unheaded staging area went from 2,411
non-erased bytes to fully erased. The next cold boot copied the runner to RAM
and wrote the canonical DYSTG0 block at the new free position (244 bytes
changed). Home stayed normal, with no guest reset. Reproduce with
`python tools/validate_two_stage_gc_restart.py`; evidence is under ignored
`.build/two-stage-gc-restart-*/`. This proves a restart choice for two
specific stages, not a complete installer. Stages 1–11 and 13–23, the
finalizer, checkpoint retirement, and a transferable installation path still
need guarded native sequencing. The fingerprints in this experiment use FNV;
production code should bind every executable stage to a stronger manifest.

The next emulator trial expands that resident callback to all 24 archived data
stages. Each module is checked against its Archive name, record length, native
payload length, and FNV fingerprint before execution; the stage itself checks
the preceding data and target before an idempotent 256-byte write. The
2,552-byte dispatcher fits inside the 4,096-byte resident slot. Starting with
stages 0–12 complete, one cold boot filled stages 13–23 (2,378 changed bytes).
Starting from the post-GC compacted image, one cold boot restarted at stage 0
and filled all 24 blocks (4,789 changed bytes). Both resulting 6,144-byte
staging spans matched the completed reference byte for byte, with zero guest
resets and the normal Home screenshot. Corrupting DYSTG12 in the interrupted
image stopped the callback before any flash change. Reproduce with
`python tools/probe_all_stages_home.py partial`, `python
tools/probe_all_stages_home.py after_gc`, and `python
tools/probe_all_stages_home.py partial --corrupt-stage 12`. Evidence is under
ignored `.build/all-stage-*/`; all records and modules were host-patched in
disposable emulator flash. This is not a transferable installer, and it does
not finalize the App record, retire its checkpoint, or establish hardware
safety. FNV is a fixture fingerprint, not an authenticated manifest.

The emulator commit experiment now uses a compact metadata table and an inline
finalizer in a 3,112-byte resident callback. It fills all 24 blocks, checks
the exact 6,144-byte GCFIXC data image, writes the new header tail and magic,
then retires GCFIXB. In the post-GC erased layout, the completed callback
changed 5,027 flash bytes, returned to the normal Home screen, and caused no
guest reset. The strict GCFIXC stack stub identifies its own Archive record;
the original stub only compared the first two name tokens and selected GCFIXB
when both records were active. With that original stub, a cold boot between
new magic and old retirement reset nine times within the emulator run. A
strict-stub-only variant stopped the reset loop but left GCFIXB active.

The final emulator variant gives the new boot hook a guarded GCFIXB retirement
step for that two-active-record window. A cold boot after stopping either
before magic or after magic converged to the same Archive bytes as an
uninterrupted commit: one active GCFIXC, retired GCFIXB, normal Home, zero
guest resets. The revised GCFIXC boot payload changes its first data block;
the disposable fixture therefore retires and replaces the archived DYSTG0
module before running the stages. This replacement is **host-patched** and
is not a calculator-side package. Reproduce the full run with
`python tools/probe_all_stages_home.py after_gc --finalize --strict-stub`,
the interruption inputs with the same command plus `--stop-after tail` or
`--stop-after magic`, and the cold-boot recovery with
`python tools/validate_resident_gc_commit_resume.py`. Passing evidence is
under ignored `.build/all-stage-after_gc-tfflmqek/`,
`.build/all-stage-after_gc-45i4fy7q/`,
`.build/all-stage-after_gc-mq4awvzb/`, and
`.build/resident-gc-commit-resume-zi6_63ho/`.

The completed strict fixture cold booted, opened Memory Management's Apps
list, completed OS GarbageCollect, then cold booted and opened the Apps list
again. GC preserved all 41 active Archive record hashes and the signed image
region; neither Apps-list visit reset the emulator. Reproduce with
`python tools/validate_resident_gc_final_gc.py`; evidence is under ignored
`.build/resident-gc-final-gc-zrtw4yzc/`. The checkpoint remains active and
the record upgrade still relies on host edits, so this does not establish a
one-click calculator installer or hardware safety. The boot-time flash writer
has only been exercised in the emulator's two-active-record control.

Guest delivery now works for the enlarged `DYSTG0` module. The emulator's
generic delete command rejects digit-named Python variables, so a guarded
native `RETSTG` program retired the old module, and a normal guest Archive
transfer created the replacement. The new 4,510-byte Archive record and its
native payload matched the host-built reference byte for byte; signed images
stayed unchanged. Reproduce with
`python tools/validate_guest_stage_replacement.py`; evidence is under ignored
`.build/guest-stage-replacement-k9w5xz_8/`. The source file must retain CRLF:
converting it to LF made the guest record two bytes shorter than the resident
manifest expected.

The next fixture avoids 24 replacements. Four new letter-named modules,
`EVSA`–`EVSD`, each write six guarded 256-byte blocks. Their native payloads
are 3,164–3,744 bytes. All four were transferred through the emulator's guest
Archive path, bringing the chain from 41 to 45 records. After a host-only copy
of the 2,720-byte resident runner into GCFIXB's extension, one cold boot
decoded those guest-created records, wrote the exact GCFIXC data, activated
the new record, retired GCFIXB, and returned to normal Home with zero resets.
Reproduce with `python tools/validate_guest_grouped_bundle.py`; evidence is
under ignored `.build/guest-grouped-bundle-qacazkz4/`. A separate
`python tools/validate_resident_gc_final_gc.py --source
.build/guest-grouped-bundle-qacazkz4/working.flash` run preserved all 45 active
record hashes and signed images through GarbageCollect. Home and the Apps list
worked before and after; evidence is under ignored
`.build/resident-gc-final-gc-y21o5_je/`. The resident runner and its boot-copy
hook still need a guest-installable upgrade from the calculator's current
4,096-byte GCFIXB record. This grouped fixture does not establish that upgrade
or a one-click hardware installer.
The transfer validator also saves its exact preboot flash image. Corrupting
one byte of guest-transferred `EVSB` stopped after `EVSA`: group 0 matched the
reference, groups 1–3 stayed erased, no GCFIXC header appeared, Home stayed
normal, and there were zero resets. Reproduce with
`python tools/validate_guest_grouped_corrupt.py`; evidence is under ignored
`.build/guest-grouped-corrupt-m131qgcy/`.

### Guest-installed resident runner migration

The host-only runner insertion above now has an emulator-only guest path.
`tools/build_resident_upgrade.py` constructs an exact-layout 12,288-byte
GCFIXB record from the current 4,096-byte physical-order emulator fixture.
It embeds the guarded grouped runner, then produces 39 non-erased 256-byte
data writes plus old-hook retirement, header tail, and final magic. The
remaining nine data slots stay erased and are checked as part of subsequent
prefix fingerprints. All 42 stages run through the emulator's Python transfer
and execution path. The resulting record matches the packaged bytes, returns
to Home after cold boot, opens Memory Management's Apps list, and leaves signed
images unchanged. Reproduce with `python tools/validate_guest_resident_upgrade.py`;
evidence is under `.build/guest-resident-upgrade-yy3wvtn9/`.

Four guest guard controls rejected an occupied target, changed old hook,
out-of-order data, and retirement before data completion with no flash change
or reset. Reproduce with `python tools/validate_guest_resident_upgrade_guards.py`;
evidence is under `.build/guest-resident-guards-nsbkhih_/`. A three-stage
interrupted install retained the old 4 KiB GCFIXB hook in the emulator;
evidence is under `.build/guest-resident-upgrade-g6typzdx/`. That partial
image also passed OS Reset RAM with both Apps opening and Archive unchanged
(`.build/gc-sdk-reset-h7px38f9/`). Resuming the remaining 39 guest stages
from that reset image produced the same packaged 12 KiB record and normal
Home and Apps list (`.build/guest-resident-upgrade-25_42y_x/`).

From the guest-installed 12 KiB record, `EVSA`–`EVSD` and a CRLF-preserving
`EVCKPA` checkpoint were guest-transferred to Archive. Cold boot copied the
resident runner, wrote GCFIXC, retired both older GCFIXB records, and returned
Home without a reset. The copied runner and checkpoint marker were checked in
RAM. Reproduce with `python tools/validate_guest_resident_bundle.py
.build/guest-resident-upgrade-yy3wvtn9/working.flash
.build/guest-resident-upgrade-yy3wvtn9/stages/bundle`; evidence is under
`.build/guest-resident-bundle-s7xpki_g/`. The CRLF requirement matters:
an LF-only checkpoint transfer made its Archive record one byte shorter and
was rejected before the corrected run.

The guest-installed 12 KiB GCFIXB and completed GCFIXC each passed separate
emulator GarbageCollect controls with active Archive payloads and signed images
unchanged, Home and the Apps list working before and after. Evidence is under
`.build/resident-gc-final-gc-awqbf7zo/` and
`.build/resident-gc-final-gc-i6wbe9x9/`. The compacted GCFIXC image also
passed OS Reset RAM and reopened EvoColor and stock SmartPad in the emulator
(`.build/gc-sdk-reset-q7stmxm8/`).

These tests use a reconstructed physical-order emulator fixture, not a fresh
dump of the calculator's current post-GC Archive. The 42-stage package is
pinned to that fixture's addresses and hashes, and is **not ready for hardware
transfer**. A fresh read-only physical layout/fingerprint preflight, a guarded
package built for that layout, transfer automation, and an interruption-safe
hardware rollout remain necessary. The one-click Reset RAM trigger remains an
independent open item.

`deliver/GCRES.py` is the first read-only post-GC physical
preflight. It scans at most 32 Archive headers, finds one active 4 KiB GCFIXB,
hashes its full data and header, locates the three active App records, and
checks the entire 12,332-byte candidate span for erased bytes. It prints
`GCHOOK`, `GCSPACE`, and `GCAPPS`. The matching emulator
fixture printed `GCHOOK 42 16 16513212 4096 0x3b3f6da3` and
`GCSPACE 16509072 1`, plus
`GCAPPS 16531896 16530316 16526176`; an occupied-byte control printed
`GCSPACE 16509072 0`.
Neither control changed Archive or signed images or reset the guest.
`python tools/validate_resident_hardware_preflight.py` reproduces both; evidence
is under `.build/resident-preflight-z1n1m356/`. The file's SHA-256 is
`eae66e42977b73047b1b0ddd847658a82c59e169d9044fb6d5281175804b6fca`.
The calculator subsequently ran this probe on OS 7.1.0.4421. Its screenshot
at `.build/usb-control/resident-preflight-result.png` printed
`GCHOOK 42 14 16521492 4096 0x3b3f6da3`, `GCSPACE 16517352 1`, and
`GCAPPS 16531896 16530316 16526176`. USB file listing showed `GCRES` only in
RAM; it was deleted afterward. No calculator-side writer or GarbageCollect was
run. The emulator's OS GarbageCollect applied to the physical-order 4 KiB
fixture produced those same record count, addresses, and GCFIXB fingerprint,
while preserving all 14 active records and the Apps list
(`.build/resident-gc-final-gc-8sz93dfm/`). This is a layout match, not a
byte-for-byte dump of hidden physical Archive records.
The measured-layout emulator package targets data at `16505064` and a header
at `16517352`; its 42 stages are under ignored
`.build/resident-upgrade-postgc-candidate/`. No stage has been run on hardware.

An attempted safer-looking commit order activated the 12 KiB GCFIXB before
retiring the old 4 KiB GCFIXB. The two-active-record emulator image then reset
twice and stayed on the TI loading screen before Reset RAM could be tested.
The screenshot and trace are under `.build/gc-sdk-reset-rx9tpsqg/`. That order
is rejected for hardware. The working retire-first sequence has a short window
after retirement and before final header magic where no GCFIXB hook is active;
the remaining stages must be resumable after a reset in that window before a
one-click hardware rollout is justified.

A distinct-name commit removes that no-hook window in the emulator. The new
12 KiB record is named `GCFIXD`, and its stack entry selects that exact name
while the original 4 KiB `GCFIXB` remains active. On the measured post-GC
layout, 41 guest Python stages completed through the new header magic. An OS
Reset RAM at that two-active-record boundary returned to Home with EvoColor
and SmartPad opening and left Archive and signed images unchanged
(`.build/guest-resident-upgrade-gu98h8_o/`,
`.build/gc-sdk-reset-gr0no77x/`). The final guarded retirement stage then
completed from the reset image; cold Home and the Apps list passed
(`.build/guest-resident-upgrade-k4nz6rd3/`). The distinct-name package's four
guard controls rejected an occupied target, changed old hook, out-of-order
data, and premature retirement without a flash change or guest reset
(`.build/guest-resident-guards-dzymsfik/`). A second package adds a runner
whose grouped-module checks target `GCFIXD`; its guarded controls passed too
(`.build/guest-resident-guards-3sxptiak/`). These are disposable emulator
trials. The calculator still has the 4 KiB `GCFIXB`; no `GCFIXD` writer has
run on hardware.

The runner-aware `GCFIXD` package under ignored
`.build/resident-distinct-postgc-candidate-v2/` then completed all 41 guest
Python stages against the measured-layout emulator fixture. Its installed
record matched the package, cold Home and the Apps list passed, and signed
images stayed unchanged (`.build/guest-resident-upgrade-lxxp9_sp/`).
Archived `EVSA`–`EVSD` plus the checkpoint then activated GCFIXC and retired
GCFIXD without a host patch or reset (`.build/guest-resident-bundle-2gjdeoot/`).
That result survived guest GarbageCollect with 19 active records and a
working Apps list (`.build/resident-gc-final-gc-3e7ki_cu/`), followed by OS
Reset RAM with EvoColor and SmartPad opening and no Archive or signed-image
change (`.build/gc-sdk-reset-v071sysg/`). The original GCFIXB grouped-module
control still passed (`.build/guest-grouped-bundle-9280ynk5/`). This remains
an emulator package and does not establish physical installation safety or an
automatic one-click resume after reset.
The intermediate GCFIXD also survived guest GarbageCollect with all 14 active
records, Home, and the Apps list intact
(`.build/resident-gc-final-gc-_q5pqh_0/`). Transferring the same archived
modules and checkpoint **after** that compaction still activated GCFIXC on
cold boot with no guest reset or signed-image change
(`.build/guest-resident-bundle-4eelk5tg/`).
The read-only `deliver/GCDPOST.py` fingerprints the 12 KiB record and both
status bytes at the measured addresses. Its SHA-256 is
`bf408e2c1d0ff506ac5e0958e616208c7a13ad426e3535c71d36e83cf7e06117`.
The installed emulator image printed `GCDPOST 42 OK 0x2c7c3f26 0 255`;
the old layout printed `MISMATCH`. Both probe runs made no guest reset or
Archive/signed-image change (`.build/resident-postflight-d_cn1xca/`).

The next calculator-side read-only piece is `deliver/GDNEXT.py` (SHA-256
`63b0158834de76ea6fa30879b1f0ca6a81164b4a5e358c9511cd3b0c3e13fc10`).
It checks the pinned OS words, three App headers, the complete old hook, the
bounded Archive chain, all 48 target blocks, and the new header. Its result
`64` through `114` means the next stage index is the result minus 64; `128`
means complete; `45` means stop. Ten emulator layouts covered erased, exact
and partial first writes, two additional prefixes, out-of-order data, header
tail, two active hooks, a guest-installed final record, and a changed App
header. Each left Archive and signed images unchanged with no reset
(`.build/resident-upgrade-status-bvbgr4gl/`). A USB-style guest sequence ran
the probe at stage 0, executed actual stage 0 and stage 1 programs, then read
stage 2 from the probe, with each writer confined to its 256-byte target
(`.build/resident-usb-sequence-hd1qyzff/`).

The current guarded package is
`.build/resident-distinct-postgc-candidate-v3/`. Its App data and header are
byte-identical to v2. Stage 0 now accepts an exact partial first-word write;
it verifies that the remainder of the target is erased before continuing.
Four emulator controls covered erased, exact partial, damaged first-word, and
occupied-later-block cases (`.build/resident-stage0-resume-iwtq18eu/`). A fresh
USB-style emulator sequence with v3 advanced from `GDNEXT 64` to `65` to `66`,
changed only the two intended blocks, and left signed images unchanged
(`.build/resident-usb-sequence-l9euzxo4/`). These results do not establish
hardware behavior; the GCFIXD writer has not run on the calculator.
The complete v3 package then ran all 41 guest stages. The installed record
matched its package, cold Home and the Apps list passed, and signed images
stayed unchanged (`.build/guest-resident-upgrade-ta8aqbsi/`).
The v4 candidate rebuilds that package with a runner that prefers a valid
`EVOMENU` carrier after later program transfers. Its 41 guest stages, GCFIXC
commit, exact `.8py2` wrapper transfer, and installed menu with post-GC
program launches passed on disposable emulator flash. The version-bound
`GDNEXT` probe passed ten progress and damage controls. A compact read-only
GCFIXD postflight replaced the older Python probe, which had stopped at its
own `LAYOUT MISMATCH` guard in this fixture; the compact probe reported success
only for the installed record. Evidence is listed in `docs/USB_CONTROL.md`.
The desktop installer defaults to v4 for offline package checks. No v4 writer
or postflight has run on the physical calculator.
Starting from that exact v3 output, the guest transferred archived `EVSA`–
`EVSD` and `EVCKPA`. Cold Home ran the resident callback and committed
`GCFIXC` without a host runner patch or reset
(`.build/guest-resident-bundle-zjxtebrv/`). GarbageCollect then preserved all
19 active records and the Apps list (`.build/resident-gc-final-gc-b77unb5w/`).
An OS Reset RAM on that compacted image restored the runner and SmartPad;
EvoColor and SmartPad opened, and Archive and signed images stayed unchanged
(`.build/gc-sdk-reset-ouqvmn5o/`). These remain disposable emulator results.

`tools/run_resident_distinct_usb.py` now has an offline package-check mode and
an explicit `--install` mode that uses the pinned USB client. It checks every
stage hash, OS version, empty RAM Python directory, File Manager selection,
`NATIVE 42` output, and the read-only next-stage result before moving on. A
local journal records each transfer and screenshot. The screenshot decoder
uses the calculator's monochrome glyphs and refuses an unknown result; a
tinted-background control decoded correctly and a damaged result line was
rejected. Only offline mode and emulator controls have run. This is a desktop
stage controller, not the requested self-launching calculator installer. It
does not yet recover automatically from an ambiguous USB interruption or
invoke an archived controller after Reset RAM.

The physical GCBOOT header is 544 bytes above the first emulator reconstruction.
The actual GCBOOT data and header hashes match after relocating that record in
the disposable emulator copy. A separate guarded replacement is packaged in
`deliver/GcFixPhysical14/`; its emulator installation and GarbageCollect tests
passed. All seven physical stages returned `NATIVE 42` on hardware, and the
postflight returned `GCFIX 42 OK 0x13123db4 0 255`. Hardware GarbageCollect
completed once and the Apps remained usable, but the Apps list cleared RAM
afterward. A later `2nd` + `mode` exit from Python made both extra tiles
disappear without a visible reset. The GCFIXB follow-up was subsequently
installed on hardware using twelve 256-byte writes and three final stages.
Its postflight passed; the Apps list opened before and after one hardware
GarbageCollect, and all 13 visible archived variables re-exported byte for
byte. One post-GC Reset RAM returned to Home with EvoColor, and the 13 visible
archived variables re-exported byte for byte. EvoColor also remained visible
after an ordinary post-GC power cycle; see
`docs/GCFIX14.md`. The old-order
`deliver/GcFix14/GF*.py` package remains stopped. The read-only `GcMap14.py`
probe unexpectedly cleared hardware RAM, so its neighboring-header result is
unavailable; the replacement stages check those headers themselves.

## Reset RAM trace, OS 7.1.0.4421

The emulator's stock-firmware control followed `2nd` + `TOGGLE` → `7` → `1` → `2` and showed **RAM Cleared** with `resets: 0`. An installed-hook fixture followed the same keys, showed the cleared screen, then entered secure exception code at `0x100bb684` and requested a CPU reset by writing `AIRCR.SYSRESETREQ` at `0x100b2642` (`resets: 1`). That secure reset is a consequence of this fixture's path, not the stock Reset RAM action to invoke from an installer.

A stock-firmware watchpoint at `0x20140610`, armed on the `RESET RAM?` confirmation screen, stopped at `0x00453c40` while zeroing that address. The OS call chain is `0x00380740` → `0x0038089c` → `0x0044c460` → `0x003b7234` → zeroing loop at `0x00453c30`; the clearing call received base `0x200f21e8`, length `0x8ba18`, and third argument `0`. The region includes the Python runtime's working RAM. `0x00380658` is the surrounding OS event loop, reached during boot before the confirmation screen. Calling `0x0038089c` directly from a Python payload would erase its own execution state. The deferred request below avoids that direct call. The emulator-only checkpoint recovery above was built later; automatic boot-time continuation remains open.

At the event-loop branch `0x00380734`, the stock confirmation path had status `12` in both `r0` and `r9`; that branch calls the clear routine at `0x00380740`.

The status producer is now traced: `0x00118724` sets the high bit on its `r0` status and branches into `0x001186f8`, which writes `0x8000000c` to the current task's status slot at `0x200131fc` in the stock confirmation trial. The event loop later reads the status and calls the RAM clearer. `tools/trace_reset_status.py` records the final write at `0x0011870a` after the `2:Yes` key.

`tools/probe_deferred_ram_reset.py` calls `0x00118724` with `r0 = 12` from a Python-launched ASM stub on disposable stock emulator flash. The Python RAM program vanished from the guest file directory, the screen showed `EMPTY`, Enter returned to the exact stock Home screenshot, and there were zero guest system resets. Archive and signed images stayed byte-identical. A control stub that simply returned `NATIVE 42` kept the Python program and shell intact. Evidence: ignored `.build/deferred-reset-ryzeikji/` and `.build/deferred-reset-25m0qdx0/`, reproduced by later runs under `.build/deferred-reset-*`. This establishes an emulator-only deferred RAM-clear request, not a hardware-safe reset API or a resumed installer.

On both the current post-GC installed-hook fixture and the emulator `GCFIXA` fixture, the same Python request reached the cleared screen but then entered the secure exception reboot path (`AIRCR.SYSRESETREQ`, one guest reset). The issue already occurs when the menu requests Reset RAM on the installed-hook fixture. The secure UART report for that menu path identifies a HardFault in nonsecure handler mode with stacked `PC = 0` after the RAM range containing the relocated vector table was cleared. A trial that restored VTOR to the OS flash table (`0x00100400`) before the Python request still rebooted; VTOR remained `0x00100400` immediately before clearing, and the new secure UART report identified a SecureFault at nonsecure `PC = 0x2009abb8`, the stack-copied GCBOOT entry, after the clear. This narrows the problem to more than the vector table alone. A robust one-click installer needs a checkpoint and a boot path that handles the post-clear state cleanly; do not use the VTOR-only trial on hardware.

These observations come from disposable emulator flash copies under `.build/reset-handler-*` and `.build/deferred-reset-*`; none is a hardware trace or a production reset hook.

The newer v5 desktop package installs the relocated EVOP runner and its
GCFIXC follow-up in guarded stages. It passed a full guest install, grouped
Archive transfers, postflight checks, and a reproducible offline release
check. It remains a desktop controller: it does not yet invoke Reset RAM or
resume itself on the calculator. No v5 stage has run on hardware.

An emulator-only guarded final reset request is now built by
`tools/build_resident_reset_request.py`. Its native payload scans the complete
Archive chain and checks the active GCFIXC record and EVCKPA checkpoint against
the measured v5 bundle before asking the OS to clear RAM through the deferred
status writer. On the disposable post-GC GCFIXC fixture, the intact request
cleared the RAM Python program and made one guest system reset; boot returned
Home with EvoColor, SmartPad, and the Apps list working. Archive and signed
images were unchanged. A damaged GCFIXC returned `NATIVE 46`, and a damaged
checkpoint returned `NATIVE 47`, each without a reset or flash change
(`tools/validate_resident_reset_request.py`,
`.build/resident-reset-request-h6nnmpw3/`). This is a final reset building
block, not automatic boot-time continuation or a hardware-safe reset API. The
generated `GCRESET.py` stays outside the v5 release package.

The same deferred OS status entry, Thumb `0x00118725` with `r0 = 12`, now has a
separate v7 package control. `validate_resident_reset_request.py` verifies the
source-built v7 bundle, derives the exact GCFIXC and checkpoint fingerprints,
then runs a native Python payload on the completed v7 emulator image. The
intact image requested one Reset RAM; after boot, Home, EvoColor, SmartPad, and
the Apps list worked, with checkpoint `0x02002e0f` and unchanged Archive and
signed images. Damaging either the active GCFIXC record or EVCKPA checkpoint
made the payload refuse without a reset or flash write. Evidence:
`.build/resident-reset-request-ovg7b9cl/result.json`. The prior v5 generated
program still matches SHA-256 `61506c949897bcc2ac512b155978fb4bb80a4de1ba3223e15434bc6fa1876a19`.
This validates a guarded reset request **after** installation on disposable
emulator flash. It does not make the v7 installation one click on hardware.

## Rebuild the pinned v5 stages

Run `python tools/rebuild_resident_v5.py --source <post-GC-flash> --donor
<12-KiB-donor-flash>` from this repository. The tool checks both measured flash
hashes before generating anything. It uses the pinned 648-byte legacy EVOP
runner image to rebuild the older base record and its 42 stages, then rebuilds
the 41 GCFIXD stages. It checks both records and the ordered stage program
bytes against pinned v5 hashes and removes the temporary directory. Pass
`--output-dir <new-directory>` to keep the generated files. `--base-dir` can
reuse an already verified base package instead of the donor flash. The tool
never writes to the calculator or replaces the existing v5 package.

The legacy runner image is generated code from the earlier resident build. It
is pinned because compiling the current runner produces 736 bytes and changes
the base record. This recovers the v5 core stages from the two measured flash
inputs, but the full local ZIP still needs its grouped-transfer wrappers,
postflight probes, and hardware screen references. It does not change the
emulator or hardware validation status of the existing v5 package.

`tools/rebuild_resident_v5_followup.py` rebuilds the three read-only probes and
five archived transfer wrappers from the verified v5 stage package, its source
flash, and the exact guest-installed GCFIXD and GCFIXC flash fixtures. It
checks those fixture hashes before writing output, verifies the regenerated
files against their pinned hashes, and keeps the existing package untouched.
Use `--output-dir <new-directory>` to retain the generated files. The release
ZIP also includes three local hardware screen references, so this follow-up
check alone does not reproduce that ZIP from source.

On 2026-12-29, the rebuilt core in `.build/resident-v5-full-rebuild-check/`
passed `validate_guest_resident_upgrade.py` for all 41 guarded stages. The
installed flash at `.build/guest-resident-upgrade-03y8cjr9/working.flash` had
SHA-256 `c1408afec97c2347da0bb55bc7343e327352015132f9f979651a433fae387514`,
identical to the earlier v5 fixture. Home and Apps list passed; signed images
were unchanged. `validate_guest_resident_bundle.py` then transferred all five
grouped records in the emulator. Its final flash at
`.build/guest-resident-bundle-pbv_yvvb/working.flash` had SHA-256
`8f1d1b57fda257f94d99776652248e54923816e4599eac7790365e83cdd49354`,
also identical to the earlier fixture. Rebuilding the three probes and five
wrappers from these newly produced fixtures matched every pinned file hash.
This is an offline emulator chain; it is not hardware validation or an
automatic on-calculator installer.

## Resident continuation across GarbageCollect

The v7 guest-installed `GCFIXD` first-Home callback provides a native resume
path after Reset RAM. With `EVCKPA`, `EVSB`, `EVSC`, and `EVSD` archived, Reset
RAM leaves the guarded `GCFIXC` target erased. After `EVSA` is transferred, the
next Reset RAM runs the callback, activates `GCFIXC`, and retires `GCFIXD`.
`tools/validate_resident_v7_wrappers.py` checks this at every transfer boundary
on disposable emulator flash.

`tools/validate_v7_gc_reset_autoresume.py` adds an interruption control: the OS
first compacts the pre-`EVSA` image with GarbageCollect, then the guest USB
client transfers `EVSA` and the OS performs Reset RAM. The callback still
completed `GCFIXC` with marker `0x55` and checkpoint `0x02002e0f`. The completed
record matched the independent v7 trial byte for byte; the other active
Archive records and signed images were preserved. Home and the Apps list
passed (`.build/v7-gc-reset-autoresume-j0v5iscu/summary.json`). The compacted
input came from `validate_resident_gc_final_gc.py --expected-hook GCFIXD`,
which also passed Home and Apps list checks.

This is automatic **native** continuation in the emulator. The archived Python
`DYRUN` script still has no demonstrated boot-time invocation, and this result
does not validate the physical calculator or a one-click hardware installer.
