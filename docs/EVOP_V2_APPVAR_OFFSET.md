# Bounded RAM AppVar payload update

The opt-in EVOP v2 callback has operation 3 and capability bit 4 for an
expected-value update at a caller-selected byte offset. The request contains
a little-endian 16-bit offset, an expected byte, and a replacement byte.
`evo_write_appvar_byte_at()` packs that request; the runner checks it again.
The v1 `write_var` pointer stays null.

This service accepts only a live, unique, 492-byte RAM `EzDcSave` AppVar with
the checked OS 7.1.0.4421 object and body layout. Offsets 32 through 491 are
inside the checked payload; offsets outside that range, a wrong name or type,
a mismatched expected byte, an Archive name collision, or a missing RAM
AppVar are refused before a store. A successful update writes one byte.
Repeating the same request returns zero without another write.

`python tools/validate_evop_v2_appvar_offset.py` runs a disposable emulator
control. It transfers a synthetic RAM AppVar, invokes a source-built EVOP
guest, and compares native USB exports byte for byte. It checks invalid
offsets and request shapes, capability gating, GarbageCollect, Reset RAM,
the missing-object refusal, signed flash, active Archive payloads, and a
legacy v1 program. The 12 KiB experimental runner is placed by the host in
copied emulator flash. This is not part of the physical calculator package.
The passing run is recorded in ignored
`.build/evop-v2-appvar-offset-ulhwcnqw/summary.json`: native export changed
only body byte 320 from 0 to 90, GarbageCollect kept it, Reset RAM removed
the RAM AppVar, and no guest reset occurred outside the requested Reset RAM.

AppVar creation, arbitrary AppVar formats and names, multi-byte updates,
hardware behavior, and a general `write_var` callback remain unverified.
