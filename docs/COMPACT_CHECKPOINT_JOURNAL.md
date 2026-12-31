# Compact combined-hook checkpoint journal

The [host model](../tools/build_combined_checkpoint_journal.py) replaces the
59-record `EVCKPB` lane **as a design**, not as an installed guest component.
It fits 58 stage checkpoints in one 1,024-byte Archive data record plus a
44-byte header. The old lane needs 59 additional Archive records and exceeds
the current 64-record scanner limit when added to the measured chain.

## Format and recovery

`EVJOUR` has a 64-byte immutable prefix containing a format version, stage
count, 32-byte manifest digest and CRC32. The remaining space holds up to
120 eight-byte slots. Every slot starts erased (`FF`). For stage *i*, two
four-byte words contain a digest-derived token. A complete token marks that
stage committed. The parser accepts a single compatible torn slot after a
contiguous run of complete slots. It rejects later programmed slots,
incompatible bits, a commit word written before its token word, unexpected
bytes outside the used slots, and record identity changes.

The host model writes only by clearing flash bits. `commit()` verifies every
committed stage target and the current target before writing a slot. A restart
can finish a torn word only when the target has the expected bytes. A crash
before commit means verifying the already-written target before marking it
complete. The terminal `header-magic` stage needs the same ordering, including
its old-record retirement guard.

The parser is address-independent: a GC-aware controller must rescan the
Archive chain, find the single active `EVJOUR` by its header/name, and verify
the immutable manifest binding before using its slots. The host tests copy
the record to different synthetic offsets; they do not establish OS
GarbageCollect behavior.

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

This is a **host format and recovery test**, not an installer. The proposed
opaque type-17 payload has not been shown to be an OS-accepted archived
variable; the existing Python record encoder includes a different data
envelope. Guest flash writes, boot-time discovery, target re-verification,
GC relocation, and on-device persistence remain unimplemented and untested
for this journal. Do not transfer this record to hardware or infer that GC
survival is fixed from the synthetic relocation test.

Run `PYTHONPATH=tools python -m unittest tools.test_combined_checkpoint_journal`
for the host interruption, corruption, order, duplicate and relocation
controls.
