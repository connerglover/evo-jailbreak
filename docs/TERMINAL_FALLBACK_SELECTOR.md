# Distinct resident fallback: emulator control

The EVJRNL2 terminal intent still needs a resident boot path while the old
`GCFIXC` is retired and the new header magic is erased. Two disposable OS
7.1.0.4421 controls narrow that boot-path requirement. They do not install a
fallback record on the calculator or complete the one-click installer.

## Selection through the gap

Run `python tools/probe_terminal_distinct_fallback.py` with the pinned ignored
`.build/journal-terminal-6_a27zwm/journal-setup.flash` fixture and emulator CLI.
The control copies the retired 12 KiB `GCFIXE` data into a new Archive record,
replaces its inner name and stack relocator with a strict `GCFIXE` variant,
and labels its Home tile `EvoProbe`. It host-seeds this record only on disposable
flash copies. It runs three cold boots: old `GCFIXC` retired with no new `E`,
`C` and `E` both active, and `C` retired with `E` active. The two `E` cases also
run the OS Reset RAM menu.

The strict `E` cases reached 17-tile Home with zero cold-boot resets; each
Reset RAM finished after one expected system reset. Selecting the fifth-row
tile showed **EvoProbe** in both cases, while the no-new-`E` control showed
**EvoColor**. The exact Archive and signed-image regions did not change during
boot, navigation, or Reset RAM. Evidence is in
`.build/terminal-distinct-fallback-*/summary.json` and the three
`*-selected.png` screenshots. The old retired `E` metadata by itself does not
establish this: its data contains an inner `GCFIXD` name. The new strict stub
and inner name are both present in the tested fallback; their individual
necessity has not been isolated.

## Read-only first-Home journal access

`python tools/probe_terminal_fallback_journal_read.py` places a 92-byte
read-only first-Home callback in the host-seeded `E` record. At the fixed
Archive address in this fixture it compares the `EVJRNL2` magic and the two
terminal-token words, records one RAM marker, then chains to the stock Home
callback. The three controls reported `0xE1` for an erased final slot,
`0xE2` for a host-seeded full token, and `0xE0` for a damaged prefix. All
reached 17-tile Home with zero cold-boot resets and unchanged persistent
flash. The token case also tests the OS Reset RAM path. Evidence is in the
ignored `.build/terminal-fallback-journal-read-*/summary.json` output.

This callback is a **read-access feasibility probe**. The token is host-seeded
without the prior 42 stage commits, so `0xE2` is not a valid completed journal
or permission to write flash. The callback uses a fixed journal address and
does not handle GarbageCollect relocation, scan duplicate records, check the
binding or stage targets, or activate the new hook.

## Integration boundary

The host-seeded `E` occupies the current combined-hook target. A real guest
installer must add and guard the distinct fallback **before** building the
EVJRNL2 journal and 43-stage package, then rebuild every layout-dependent
hash and address. The fallback needs a GC-aware Archive scan and complete
terminal-intent verification before a magic write. The separate guest
installation below does not establish interrupted recovery or physical behavior.

## Guarded guest installation in separate geometry

`python tools/validate_terminal_fallback_guest_install.py` builds the same
strict `GCFIXE` candidate for the pinned EVJRNL2 source, then transfers and
runs 13 guarded Python/native stages in the disposable emulator. Eleven stages
write the non-erased 1 KiB data blocks; the last two write the 40-byte header
tail and then the four-byte magic. Every stage checks OS instruction words and
the exact existing Archive span; each data stage also checks the committed
prefix and remaining erased target. The validator compares persistent flash
after every guest stage and accepts only the intended target bytes. The final
Archive is byte-identical to an independently constructed candidate, with old
`GCFIXC` still active. The source flash is copied and stays untouched.

The guest-installed `E` showed **EvoProbe** after cold boot and OS Reset RAM.
On a *separate host-seeded copy*, retiring `C` did not remove `EvoProbe` after
either boot. A second installed copy underwent OS GarbageCollect: all active
Archive payloads and signed images were preserved, and `EvoProbe` remained
selected after cold boot and Reset RAM. The saved trial is
`.build/terminal-fallback-guest-install-h57w_9h0/summary.json`.

This verifies fallback placement and survival. The fixed-address read-only
callback above has not been added to this guest candidate, so this trial makes
no EVJRNL2 recovery claim.

## Guest retirement after fallback installation

`python tools/validate_terminal_fallback_guest_retire.py` starts from the
pinned guest-installed `E` flash above. Its native stage checks the OS build,
the new `E` data and header, the old `C` record, and the existing Archive span
before clearing the old `C` status byte. The guest run changed **exactly one
byte** and printed `NATIVE 42` without resetting. A validator screen-hash
check initially used another Python variable's name and stopped after this
successful write; the saved flash was inspected, and the lifecycle resumed
with `--resume .build/terminal-fallback-guest-retire-ifgjwrpc`. The retirement
stage was not rerun.

From that guest-produced no-`C` flash, cold boot and OS Reset RAM selected
**EvoProbe**. On a separate copy, OS GarbageCollect preserved every active
Archive payload and the signed images; cold boot and Reset RAM still selected
**EvoProbe** after compaction. The evidence is
`.build/terminal-fallback-guest-retire-ifgjwrpc/summary.json`.

`python tools/validate_terminal_fallback_guest_retire_refusal.py` is an
independent guest negative control. It changes one erased padding byte in the
new `E` record on another copy, then runs the same guarded retirement stage.
The screen showed `NATIVE 46`, the old `C` stayed active, and persistent flash
remained byte-identical with zero guest resets. Evidence is
`.build/terminal-fallback-retire-refusal-rkimgpv1/summary.json`.

This proves a guest-installed fallback can hold Home through a guest-produced
no-`C` gap. The fallback still occupies the current combined-hook target. A
new package must place it before EVJRNL2 and rebuild all stage addresses and
bindings; full journal authentication and autonomous new-`C` activation have
not been tested.
