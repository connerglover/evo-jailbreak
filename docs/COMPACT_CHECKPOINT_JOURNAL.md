# Compact combined-hook checkpoint journal

The [host model](../tools/build_combined_checkpoint_journal.py) replaces the
59-record `EVCKPB` lane **as a design**, not as an installed guest component.
An [emulator guest trial](COMPACT_JOURNAL_GUEST.md) has since validated one
OS-wrapped journal record through Reset RAM and GarbageCollect.
It fits 58 stage checkpoints in one 1,024-byte inner journal; the tested OS
Python envelope makes a 1,064-byte Archive record plus a 44-byte header.
The old lane needs 59 additional Archive records and exceeds
the current 64-record scanner limit when added to the measured chain.

## Format and recovery

`EVJOUR` v2 has a 64-byte immutable prefix containing a format version, stage
count, 32-byte manifest digest and CRC32. The remaining space holds up to
120 eight-byte slots. Every slot starts erased (`FF`). For stage *i*, two
four-byte words contain a digest-derived token. A complete token marks an
ordinary stage committed. The last token is a **terminal intent**: it must
be complete before the hook header magic is written. The parser accepts a
single compatible torn slot after a
contiguous run of complete slots. It rejects later programmed slots,
incompatible bits, a commit word written before its token word, unexpected
bytes outside the used slots, and record identity changes.

The host model writes only by clearing flash bits. `commit()` verifies every
committed stage target and the current target before writing a slot. A restart
can finish an ordinary torn word only when the target has the expected bytes.
A crash before commit means verifying the already-written target before
marking it complete. The terminal `header-magic` stage is different: after
all prior stages and the old-record retirement verify, persist its intent
token while magic is erased, then write and verify the exact magic. A full
intent token with erased magic is pending; full intent plus exact magic is
done. Magic before intent, corrupt magic, or prior-stage drift is refused.

The parser is address-independent: a GC-aware controller must rescan the
Archive chain, find the single active `EVJOUR` by its header/name, and verify
the immutable manifest binding before using its slots. The host tests copy
the record to different synthetic offsets; they do not establish OS
GarbageCollect behavior.

## Version boundary

The saved `journal-first-install-wahdqwgc` guest trial uses `EVJRNL1`, prefix
version 1 and the `EVJOUR-binding-v1` digest. Its final slot means a completed
stage, because that trial preceded the terminal-intent handoff. Historical
validators import the frozen
[v1 model](../tools/build_combined_checkpoint_journal_v1.py) explicitly.
Current builders and the host controller use `EVJRNL2`, prefix version 2 and
`EVJOUR-binding-v2`; they reject the saved v1 record. Never reinterpret v1
slot 42 as v2 terminal intent or use the legacy model for a new package.
The pinned artifact regression is
`PYTHONPATH=tools python -m unittest tools.test_combined_checkpoint_journal_legacy`.

## Binding without a hash cycle

The current combined stage manifest binds `source_sha256` and each stage's
program/source hashes. Those values describe a specific pre-install flash
image. Inserting a journal record first changes that image and the final
hook addresses, so copying the old manifest digest into the journal would
bind the wrong installation. Rebuilding a manifest while including mutable
journal slots in its source hash would also create a cycle.

Integration should follow this order:

1. Reserve the journal's single Archive record and the final hook span in a
   measured, erased layout. Fix their addresses before generating stage
   programs.
2. Build the final hook bytes and stage targets for that layout. The host
   `binding()` function derives the journal digest from immutable hook bytes,
   the measured layout, old-record position, ordered stage labels, target
   addresses, lengths and content hashes. It validates the geometry and
   stage hashes from the combined-stage manifest. It deliberately excludes
   the manifest's source hash and stage program/source hashes. The layout
   passed to `binding()` must contain immutable measurements only; do not add
   a hash of the journal, a mutable slot, or a stage program embedding the
   digest there.
3. Encode the digest in the journal prefix. Build stage programs and a guest
   controller that verify the current flash and the journal identity at every
   step. Stage-program source hashes may live in an outer host package
   manifest, which is checked by the PC before transfer.
4. Write journal data, header tail, then header magic last. Confirm the OS
   recognizes and preserves the record before writing any combined-hook
   stage. Have the guest controller rescan after every GC or reset. If GC
   changes a stage target or old-record position, stop and rebuild/reverify
   the binding; the host model refuses an automatic resume at stale targets.

## Current limits

This is a **host format and recovery model**, not an installer. A raw type-17
payload cold-booted but was absent from the OS directory. A 1,064-byte
Python-envelope record containing the 1,024-byte journal was guest-written,
listed by the OS after cold boot, and preserved byte-for-byte through Reset
RAM and a relocating GarbageCollect in a disposable stock guest. See the
[guest evidence](COMPACT_JOURNAL_GUEST.md). The combined stage layout has not
yet been rebuilt around that record. The storage trial predates the v2
terminal-intent protocol. A guest v2 progress writer, verified stage
execution, and a self-resuming controller remain untested. An independent
boot-handoff mechanism must discover the journal and resume or safely reject
a pending intent after Reset RAM; the host controller cannot supply that boot
path. Do not
transfer this record to hardware or infer full installer GC survival from
the storage trial.

Run `PYTHONPATH=tools python -m unittest tools.test_combined_checkpoint_journal`
for the host interruption, corruption, order, duplicate and relocation
controls.

## Host controller oracle

The [host controller](../tools/run_combined_checkpoint_journal_host.py) runs
one manifest stage at a time against a supplied mutable **synthetic** flash
image. Before invoking its runner callback, it hashes that stage's program
file and compares it to `program_sha256`. After the callback, it checks for
changes outside the target, illegal flash bit increases, and incomplete or
wrong output. Only then does it commit an ordinary journal slot. For the
terminal stage it persists intent first, then invokes the header-magic writer
on the next step. On reentry, it verifies every already-committed target. A
complete ordinary target with an erased or torn slot is committed without
rerunning the stage program.

The outside-target check happens **after** the callback has mutated the byte
array. It detects a bad synthetic run; it cannot prevent a bad program from
writing physical flash. A callback that raises can leave partial synthetic
flash and an unadvanced journal, just as an interrupted hardware write could.
This oracle does not provide hardware-safe execution, OS Archive acceptance,
or a one-click guest installer. Run
`PYTHONPATH=tools python -m unittest tools.test_run_combined_checkpoint_journal_host`
for its 43-stage synthetic controls.
