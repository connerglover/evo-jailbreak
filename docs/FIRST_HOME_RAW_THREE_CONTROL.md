# First-Home raw three-stage control

`python tools/validate_first_home_raw_three_guest.py` builds a disposable OS
7.1.0.4421 flash fixture. It host-seeds an active fallback `GCFIXE`, one
`EVJRNL2` (`EVJOUR`) record, three exact Python Archive carriers (`COMBA`,
`COMBB`, `COMBC`), and one `COMBHS` consistency manifest. It then cold boots
the emulator. The first-Home E callback checks the Archive chain, unique
carrier and manifest identities, SHA-256 of each **complete** carrier record,
and the ordered journal prefix before calling each guarded combined stage at
`0x20173000`. The stages install only indices 0, 1, and 2. The terminal
stage 42 header magic is never invoked.

The fixture is deliberately **host seeded and pre-GarbageCollect**. Its
`COMBHS` payload is excluded from the stage binding so that E bytes can be
finalized before the journal digest, stage bytes, and carrier SHA values are
known. This is a consistency check, not an authentication root: an adversary
who can edit both a carrier and `COMBHS` can recompute its SHA. Do not package
this as a hardware installer. A later secure design needs an independently
trusted public key in E, a signature over the finalized carrier manifest,
and a trusted pin of E/key bytes. The current controller also pins Archive
addresses, so it needs a relocation design before GarbageCollect.

The validator asserts exact persistent flash deltas, unchanged signed image
bytes, Home return, and zero unexpected guest resets. It exercises fresh
progress 0, resumed progress 1/2/3, a first-word torn slot, isolated carrier
and journal corruption, and an OS Reset RAM after progress 3. The generated
`summary.json` in `.build/first-home-raw-three-*` records the case results.
The duplicate active `COMBHS` control causes an OS reset loop before the
first-Home callback can report a refusal; persistent and signed flash remain
byte-identical. This is an OS-level negative result, not a callback pass.
Use `--reuse-fixture PATH` to rerun guest cases from a previously built,
verified host-seeded fixture without rebuilding the 43 generated stages.

Reset RAM **during** unfinished installation is not verified. An exploratory
emulator attempt stopped before the menu action: its Home save-state came from
progress 3, while the flash file had progress 1, and the emulator rejected the
mismatch (`save state was taken with other flash contents`). A valid control
needs a Home state created from that same pending flash while deferring the
first-Home callback through RAM-only state. No reset or Archive write occurred
in the rejected attempt.

A later [same-flash emulator control](PENDING_FIRST_HOME_RESET_CONTROL.md)
used debugger edits to guest RAM only, reached Home with progress 1 or a torn
slot still pending, then ran the OS Reset RAM menu. Both resumed to progress 3
with exact Archive changes. This is a test technique, not an installer step.
