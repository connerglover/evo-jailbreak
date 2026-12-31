# Guarded GD17-to-dual migration trial

The starting point is a saved **post-GD17 disposable guest** flash, SHA-256
`28274b84159d28c74996c81b8ff4368f1b5bb5624fea705041bf622bd40f4174`.
The separate physical GD17 certificate is independently reviewed at SHA-256
`5af47b8860b2613e9386404ccc94710044570750699c1c52a8c8ac3861916570`.
The physical calculator's full flash has not been dumped; this is a guest
continuation from the audited boundary, not a new hardware measurement.

`tools/build_v7_gd17_dual_migration.py` verifies the reviewed certificate,
the 13 user Archive records, signed images, exact 4,608-byte GD00–GD17
prefix, and erased suffix. It rebuilds the remaining 20 non-erased data
stages (GD18–GD26 and GD32–GD42), then header-tail, header-magic, and old
hook retirement. The 23 compiled Python writers match the frozen v7 package
SHA-256 values **byte for byte**. GD27–GD31 and GD43–GD47 are erased data
blocks and have no write stage. Build evidence:
`.build/v7-gd17-dual-migration-a/migration-index.json`.

The 23-stage disposable guest continuation completed the original
`GCFIXD`, retired the 4 KiB `GCFIXB`, reached Home, and opened the Apps list.
Its persistent flash is byte-for-byte identical to the earlier
host-constructed completed-D fixture. Evidence:
`.build/guest-resident-upgrade-99ylwzw4/summary.json`.

`tools/validate_v7_gd17_migration_controls.py` tested GD18 as a real guest
writer. A host-seeded compatible partial word finished correctly. An
incompatible partial word and a corrupt GD00–GD17 prefix caused zero
persistent writes. A disposable one-use claim blocked replay and also
blocked an incomplete, ambiguous attempt before transfer. Evidence:
`.build/v7-gd17-migration-controls-3fh_o8ts/summary.json`.

The successor `GCFIXE` append from this completed guest image is still being
validated. These tools expose no physical port or unattended hardware
writer. A future physical continuation still needs fresh read-only probes,
backup comparison, one-use stage review, and a separate hardware decision.
