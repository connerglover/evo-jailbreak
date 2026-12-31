# Rebased first data stage after an early resident hook

The current v7 `GD00` targets `0x00fbd8e8`. A guest-installed 12 KiB
`GCFIXD` record occupies that address, so the original writer refuses.
`tools/validate_v7_rebased_early_hook_gd00.py` tests a separate candidate
layout on disposable emulator flash. The guest source has 15 Archive records
and one active 12 KiB `GCFIXD` record. Its free pointer is `0x00fbd8bc`; the
next 12 KiB data record could begin at `0x00fba8bc`. The complete 12,332-byte
data and header span there is erased.

The validator source-builds a new 256-byte `GD00` writer for that lower
address. Its guards fingerprint three existing App headers, the full active
resident record, and the **entire** erased target span. The program is sent
as a guest RAM Python variable and manually run:

| Guest case | Result | Persistent flash change |
| --- | --- | --- |
| Entire new target erased | `NATIVE 42` | 243 bytes, all in the first 256-byte block |
| First target byte occupied | `NATIVE 46` | None |

The positive block matches the source v7 data hash. Both cases had zero
resets, kept the 15-record Archive chain, all active record bytes, and signed
images unchanged. The later 12,076 target bytes remained erased. Evidence:
`.build/v7-rebased-gd00-o3h0tbz6/summary.json`.

This proves a **noncolliding manual first writer**, not boot-time invocation
or a complete regenerated manifest. The installed `GCFIXD` callback does not
select `GD00` on Reset RAM. A transferable early callback, remaining data
writers, header activation, retirement, interruption controls, and a full
guest Reset RAM test of that transferable package are still required.

## First-Home callback with a guest-archived stage

`tools/validate_v7_rebased_early_hook_reset.py` takes the same 15-record
guest image and **host-patches** its resident hook for an emulator experiment.
It source-builds an 800-byte Archive stage decoder and a 76-byte Home wrapper.
The hook copies them into RAM at boot; the wrapper invokes the decoder once
on first Home. This replaces the hook's prior final-install runner slot in
the disposable image and is not a transferable upgrade.

Archiving `GD00` consumes Archive space. The guest USB transfer created a
2,621-byte active Python record at `0x00fbce7c`, bringing the record count to
16 and the free pointer to `0x00fbce50`. A source-built writer bound below
that record targets `0x00fb9e50`; its complete 12,332-byte target span was
erased before the OS Reset RAM command.

After Reset RAM, the first-Home callback ran without opening Python. The
valid stage returned marker `0x55` and changed 243 persistent bytes, all in
the exact first 256-byte block. Home rendered normally. A separate guest
transfer changed one valid hexadecimal digit in the archived payload. The
decoder returned marker `0x67` and made no persistent flash change. Both
cases preserved signed images and every active Archive record. Evidence:
`.build/v7-rebased-home-reset-0lhh_29m/summary.json`.

This establishes the **stage selection and Reset RAM mechanism** on a
host-patched emulator fixture. The older manual stage target above is valid
only when its carrier stays in RAM; an archived carrier must use the lower
target measured here. The next section tests a transferable early hook.

## Source-built transferable early hook

`tools/validate_v7_transferable_early_hook.py` now builds the modified 12 KiB
`GCFIXD` data and header as a guarded Archive upgrade from the 14-record
`GCFIXB` guest source. It packages 34 native writer stages, including the
header and old-hook retirement. The existing guest installer transferred and
ran every stage, verified the exact installed record, then opened Home and
the Apps list with zero resets. The old 4 KiB hook was retired; signed images
and all prior active Archive record bytes were preserved.

The trial then used guest USB to archive `GD00`. This produced 16 Archive
records, stage data at `0x00fbce7c`, and free position `0x00fbce50`. After the
calculator OS Reset RAM path, the source-built first-Home callback ran the
rebased writer at `0x00fb9e50`: marker `0x55` and 243 changed bytes, all in
the intended 256-byte block. A separate run changed one valid hex digit in
the archived stage payload; the decoder returned `0x67` and changed no
persistent byte. Both runs reached the exact Home screen and preserved the
signed region and every active Archive record. Evidence:
`.build/v7-transferable-early-hook-2lbdf853/summary.json`. The installed
early-hook flash SHA-256 is
`02aa25420125a02a08f27f2cb6543197058b76c94b1ad008cb71b7b348f35171`.

This proves a **transferable one-stage early-resume prototype in the guest**.
The bootstrap still requires 34 host-driven Python stages, and the new hook
uses the 4 KiB slot previously occupied by the final GCFIXC follow-up runner.
The complete rebased writer sequence, final-runner coexistence, autonomous
bootstrap, interrupted-stage recovery, and hardware validation remain open.

## Lifecycle regression on the installed early hook

`tools/validate_v7_transferable_early_hook_regression.py` reused the saved
guest-installed hook image, with no stage rebuild. OS GarbageCollect finished
normally, and the Apps list opened before and after compaction. A fresh cold
boot reached Home. EvoColor's selected outer diamond was cyan; moving focus
away changed 1,080 icon pixels to muted blue, and reselecting restored cyan.

The guest then performed OS Reset RAM. It returned Home, a separate cold boot
reached Home, the Apps list opened, and the selected/idle icon control passed
again. All 14 active Archive record hashes and signed-image bytes matched
the pre-GC image through these checks. Evidence:
`.build/v7-transferable-early-regression-yh94u4z1/summary.json`.

The resident slot that previously held the final GCFIXC follow-up runner is
used by this early-stage decoder. This regression does **not** establish
GCFIXC installation, EVOP execution, or the complete SDK lifecycle on the
new hook. A design that houses both the early decoder and final runner is
still required.

The physical calculator has already written `GD00`–`GD10` at the original
target. This rebased layout cannot directly resume or migrate that device;
it is an emulator-only design experiment and does not change the guarded
physical GD11 recovery procedure.

## EVOP carrier and early decoder coexistence

`tools/validate_v7_early_hook_evop_coexist.py` reused the saved guest image
after its first-Home `GD00` run. It transferred an archived `COLTOG` EVOP
carrier, then cold-booted and launched it. The blue/cyan screen appeared,
`Up` changed it to red/yellow, and `Y=` returned to the exact Home screen.
The selected cyan versus idle muted-blue EvoColor icon changed exactly 1,080
pixels and restored on reselection. The same launch, key, exit, and focus
checks passed after OS GarbageCollect. The Apps list opened on both sides of
GC; all active Archive payload hashes, including the carrier and original
user records, and the signed-image bytes were preserved. Evidence:
`.build/v7-early-evop-coexist-evbz65kc/summary.json`.

This confirms that the existing EVOP runtime prefix in the source-built
12 KiB `GCFIXD` record coexists with the early `GD00` decoder. The decoder
occupies the slot previously used by the *GCFIXC follow-up installer runner*.
That final runner was not exercised in this control; the combined record is
tested below. This result is emulator-only and
does not migrate the current physical installation.

## Combined early decoder and final follow-up runner

`tools/validate_v7_dual_runner_capacity.py` source-builds a guarded 12 KiB
`GCFIXD` variant. Its extension contains the 2,720-byte GCFIXC follow-up
runner at offset 8,192, an 800-byte GD00 decoder at offset 11,264, and a
40-byte dispatcher at offset 12,064. The existing boot hook copies the whole
4 KiB extension into RAM. A 68-byte Home wrapper calls the dispatcher: it
tries GD00 and calls the follow-up runner only when GD00 is absent. There are
536 unused extension bytes across the two gaps. The EVOP runtime prefix is
preserved except for the Home wrapper.

In the disposable guest, 45 guarded stages installed this record from the
14-record GCFIXB source. The installer verified its exact data, Home, Apps
list, and signed images. A guest-transferred GD00 made 16 Archive records.
OS Reset RAM reached the exact Home screen and wrote the expected first 256
target bytes; the first-Home marker was `0x55`. RAM reads matched both ends
of the follow-up runner and decoder to their installed flash bytes. All
original active user Archive records and signed-image bytes were preserved.
Evidence: `.build/v7-dual-runner-ogheyyrs/summary.json`.

This proves layout capacity, guarded guest installation, and positive GD00
resume. The GCFIXC follow-up runner was rebuilt with the new hook-prefix
fingerprint and copied to RAM, but its *activation* was not tested in this
capacity control. The follow-up controls below use a separate guest fixture
with grouped EVSA-EVSD/EVCKPA modules and no conflicting GD00 target. The 45-stage bootstrap remains
host-driven. The physical GD00-GD10 installation uses another layout and is
outside this experiment.

## Follow-up activation control

`tools/validate_v7_dual_runner_followup.py` reused the saved 15-record
guest-installed dual hook. All four grouped EVSA-EVSD modules embed the old
hook-prefix fingerprint, so the control rebuilt them for `0xf40d49f0` and
rebuilt the follow-up runner's module metadata. It patched only that runner
in a disposable copy of the installed record, then transferred EVSA-EVSD
and EVCKPA through the emulator guest. The first Home callback installed
the 6 KiB GCFIXC record, retired GCFIXD, reached the exact Home screen, and
returned marker `0x55`. The checkpoint and runner RAM checks passed. The
signed images and all prior active user Archive records matched the source.
With a damaged EVSA payload, the callback returned `0x67`, left the GCFIXC
target erased, and reached Home without a reset. Evidence:
`.build/v7-dual-followup-wkz_rxu_/summary.json`.

This is a **host-patched runner control**, because the saved installed hook
still holds the pre-rebind runner. The transferable dual record below includes
the rebound module table at build time and was guest-installed again. The
control used the base EVSA module: a damaged later module can leave earlier
data blocks written before refusal. The next section rebuilds the gated EVSA
preflight against all rebound module fingerprints for a no-write later-module
refusal guarantee. Neither path is a physical install.

## Transferable dual record with gated grouped modules

`tools/build_v7_dual_rebound_bundle.py` rebuilds EVSB-EVSD for the dual
hook's prefix and derives their Archive fingerprints from guest transfers.
It uses those fingerprints to rebuild EVSA's all-module preflight, then
rebuilds the 2,720-byte follow-up runner's module table. The
`--full-bundle` mode of `tools/validate_v7_dual_runner_capacity.py` includes
that runner in the source-built 12 KiB GCFIXD record **before** its 45
guarded guest installation stages. This variant has hook data SHA-256
`9e7c9fe337466072f0cc22a78ca18a9e3ab8d8370bad625373515ecd6e1cbf9f`.
Guest-transferred GD00 still resumed on Reset RAM with marker `0x55`, an
exact RAM copy, and preserved signed and active user Archive bytes. Evidence:
`.build/v7-dual-runner-g10y99y5/summary.json`.

`tools/validate_v7_dual_runner_transferable.py` reused that installed hook
without a host patch. Guest-transferred EVSA-EVSD and EVCKPA installed
GCFIXC, retired GCFIXD, and returned Home with the expected checkpoint.
In a separate guest copy, one changed EVSB payload digit caused EVSA's
preflight to return `0x6b`; all 6,188 bytes of the GCFIXC data and header
target stayed erased. The signed images and prior active user records were
preserved. Evidence: `.build/v7-dual-transferable-zivrsxl8/summary.json`.

The original physical GD00-GD10 layout cannot use this candidate. Its
bootstrap still requires 45 host-driven native stages, so it is not yet a
one-click installer or a hardware-tested package.
