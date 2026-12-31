# GD17 dual migration bundle

The three physical GD17 USB exports for each of 13 user variables are
byte-identical. They are the saved **physical content baseline**. The older
post-GD17 guest image matched 12 decoded payloads; its `EzDcSave` payload
byte 92 was `1`, while the physical export was `0`. Both variable length
and tokenized name matched. The export does not contain the calculator's raw
44-byte Archive header, so that physical header cannot be compared byte
for byte. Evidence: `.build/v7-gd17-physical-backup-audit.json` from
`tools/audit_v7_gd17_backup_match.py`.

`tools/build_v7_gd17_physical_rebased_guest.py` changed only VMA
`0x00fc19a4` in a **disposable guest**. Its Archive headers and signed bytes
were unchanged. All 13 resulting guest USB CBOR exports matched the physical
exports after removing WebTILP's two framing bytes. Home and the Apps list
opened. Evidence:
`.build/v7-gd17-physical-payload-guest-a/summary.json`. This establishes
a matching saved content fixture, not a live physical flash dump.

`tools/build_v7_gd17_transfer_bundle.py` regenerates the original D
completion and rebound E from source. Its ZIP stores the 23 remaining
original D writers, 44 guarded E writers, their assembly sources, the
E-bound GD00 carrier, GCFIXC grouped modules, and SHA-256 file index. Its
input manifest pins the corrected GD17 guest hash, reviewed physical GD17
certificate, signed region, all 13 guest Archive records, and three saved
physical backup exports per variable. The ZIP contains **hashes only** for
user backups; it does not include the variables themselves. The first build
is `.build/v7-gd17-dual-transfer-v1.zip`, SHA-256
`820810369b5b98cedad31848e047954ce655205349e489bd7f6ea7d282487e77`.

`tools/run_v7_gd17_transfer_guest.py` accepts that ZIP, a matching guest
flash, and the saved backup folder. It has no serial-port or hardware
dispatch option. It creates a one-use claim before each transfer and a
completed record only after `NATIVE 42`, exact target bytes, and a
persistent-flash scope check. Planned pauses resume after verified completed
stages. An incomplete claim stops automatic replay for manual reconciliation.
After D and E, it guest-transfers the four grouped modules and checkpoint,
then requires the GCFIXC callback to activate while retaining the original
D record. The bundle groups describe the D completion, E append, and
follow-up activation separately.

The ZIP was tested from a fresh guest output root. The first two D stages
completed, then a separate `--resume` process verified their claims and
continued the same image. `tools/validate_v7_gd17_transfer_controls.py`
tested the packaged GD18 writer directly. A compatible host-seeded partial
flash word completed, while an incompatible word wrote zero persistent
bytes. Altering one saved backup copy, the guest user byte, or a signed byte
was refused before output. A durable claim without `complete.json` was
refused before any resumed transfer. Evidence:
`.build/v7-gd17-transfer-controls-hyooz_j2/summary.json`.

The resumed run completed all 67 D and E stages from the corrected guest,
then transferred the packaged four-module follow-up. It activated GCFIXC,
retired E, and kept the original D active. The 16-record pre-follow-up
Archive had D at data VMA `0xfbd8e8` and E at `0xfba8bc`; the 22-record
follow-up Archive added GCFIXC at `0xfaa2f8`. Evidence:
`.build/v7-gd17-dual-transfer-guest-a/summary.json` and
`.build/guest-resident-bundle-uig03xzl/working.flash`.

`tools/validate_v7_gd17_transfer_gc.py` started with that final guest.
Cold Home and the Apps list opened before and after one OS GarbageCollect;
active record hashes, 13 original guest user-record hashes, and signed bytes
were preserved. OS Reset RAM afterward preserved them again. Evidence:
`.build/v7-gd17-transfer-gc-jowe60ih/summary.json`. The Archive scanner
cannot name every variable type, so this check matches raw-record hashes
rather than relying on parsed names.

Physical dispatch remains disabled. The saved physical exports describe user
payloads, but they cannot prove the current device's hidden Archive bytes
or stage prefix without fresh device checks. The guest runner does not
perform a hardware migration and is not a one-click calculator installer.
