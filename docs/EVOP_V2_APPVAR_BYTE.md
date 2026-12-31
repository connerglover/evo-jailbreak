# EVOP v2 RAM AppVar byte prototype

This emulator-only prototype adds capability bit 2 to the existing optional
EVOP v2 callback table. It leaves the v1 table prefix and its null `write_var`
slot unchanged. The `EVO_V2_OP_APPVAR_BYTE200` operation accepts exactly two
bytes: expected and replacement. It updates byte 200 of a live RAM AppVar
named `EzDcSave` and returns 1 for a change, 0 if already updated, or a
negative refusal. No AppVar creation service is exposed by the guest callback.
The public AppVar wrapper uses the same generic typed-write gate as the List
wrapper. An AppVar-only table can reach operation 2; a table advertising only
the List capability cannot dispatch it.

The callback checks the exact name, type 8, operation, size, RAM address
bounds, stock OS instruction fingerprints, live object-table kind and format,
exact name tokens, unique RAM object, data header, and active Archive name
collision before writing a single byte. It refuses a mismatched expected
value. This is a proof of a bounded update to one known AppVar format, not a
general byte-writing interface. The one-byte store is logically atomic in
the emulator; no hardware power-loss property is claimed.

Run `cargo build --release --bin emu_ram_appvar_transfer` and
`python tools/validate_evop_v2_appvar_byte.py` with the Python `cbor2`
package available. The validator builds a
zero-filled, format-valid `EzDcSave` fixture from constant bytes, transfers
it to a disposable emulator's RAM, and installs a source-built guest in
Archive. Native USB exports prove that only byte 200 changes from 0 to 90.
Wrong name, type, size, operation, and expected-byte controls refuse. The
fixture remains intact across GarbageCollect, disappears on Reset RAM, and
the guest refuses an update after the reset. The archived guest and an
existing v1 Color Toggle carrier still open. Active
Archive payloads and signed OS images are compared before and after.

The OS object shape and `EzDcSave` payload header are tied to 7.1.0.4421.
The test's 12 KiB runner is laid out by the host for the emulator and is not
the current calculator package. General AppVar creation, names and formats,
allocation/rollback and physical validation remain open.

`cargo build --release --bin emu_reactivate_appvar_collision` followed by
`python tools/validate_evop_v2_appvar_collision.py` runs the same-name Archive
collision control. The OS creates a genuine archived `EzDcSave` record, then
retires it when the RAM copy is transferred. The emulator-only helper changes
only that retired record's status byte back to active and saves a matching
state. A cold OS export confirms the archived AppVar; the live state retains
the RAM copy. The guest updates byte 200 without the collision and returns
`UNAVAILABLE` with it. Native RAM export, Archive flash, and signed images
remain unchanged in the refusal case. This deliberately duplicated state is
host synthesized; ordinary OS transfer policy did not leave both records
active, and this test makes no hardware claim.
