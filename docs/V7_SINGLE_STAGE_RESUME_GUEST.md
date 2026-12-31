# One guarded GD stage after Reset RAM (guest proof)

`tools/build_v7_stage_resume_evop_guest.py` builds an archived EVOP/1 carrier
and an `EVCKPB` checkpoint for a disposable OS 7.1.0.4421 emulator fixture.
The carrier is 2,520 Archive data bytes; the paired guest hook is built with
`python tools/build_v7_auto_evop_hook_guest.py --carrier-length 2520`.
The checkpoint's full SHA-256 manifest is the pinned 12,288-byte GCFIXD data
image; its next-stage field is 0 and its sequence is 25. The carrier checks
the exact active checkpoint record, its 7,168-byte GCFIXC hook, the adjacent
consumed `EVRST` marker, and an erased target span before writing.

The stage writes the actual first 256 data bytes of the pinned GCFIXD image
(SHA-256 `9f92bc367c5637f4f65ac2051eff1ee77750d241dc0a3c555ab70d0d7a88cdec`)
into a new free staging span. It accepts a matching word prefix, requires the
remaining words and suffix erased, reads the block back, then clears one
`EVRST` bit as a durable completion marker. A retry checks the completed
block and makes no Archive write. A conflicting word, changed checkpoint, or
damaged `EVRST` marker refuses without writing Archive. Active records with
duplicate relevant names or wrong lengths also fail closed.

`python tools/validate_v7_single_stage_resume_guest.py` transfers `EVCKPB`
and `EVCOMP` with guest USB onto copied flash. Its disposable run at
`.build/v7-single-stage-resume-r0r8nis7/summary.json` passed a full write,
host-staged 64-byte prefix resume, conflict, damaged-checkpoint and
damaged-marker refusals, and idempotent retry. In a separate path, the OS
Reset RAM menu ran and the host-seeded boot hook opened `EVCOMP` without a
post-reset key. The foreground carrier wrote the same block and completion
bit. A subsequent cold boot returned Home without another Archive write.
All paths left signed images and unrelated Archive bytes unchanged.

One targeted [GC-after-prefix control](../tools/probe_v7_stage_gc_after_prefix_guest.py)
used copied flash with only the first 64 GD00 bytes staged. The OS completed
GarbageCollect without a reset, kept every active Archive payload and signed
image, discarded the unheaded prefix, and moved the free target from
`0x00fa4b90` to `0x00faa414`. A subsequent foreground launch found the new
erased target and wrote the exact GD00 block there before completing the
marker. Evidence: `.build/v7-stage-prefix-gc-seqtgu9_/summary.json`. This
proves restart from a changed free position for this single stage. It does
not preserve unfinished bytes through compaction.

This is an intermediate installation proof. The 7,168-byte hook was
host-seeded in the first run. The integrated run used
`python tools/validate_v7_auto_evop_install_guest.py --stage-resume-2520`
to install that hook through 29 guarded guest stages, then
`python tools/validate_v7_single_stage_resume_guest.py --guest-installed-hook .build/v7-auto-evop-install-r214xqal/working.flash`
to transfer the checkpoint and carrier and resume GD00 after the OS Reset RAM
menu. The full-write, prefix, conflict, damaged-checkpoint, damaged-marker,
retry, auto-launch, and cold-boot controls passed; evidence is in
`.build/v7-single-stage-resume-2b2g40bh/summary.json`. The integration test
sets the one-bit EVRST arming marker on a disposable host copy before Reset
RAM. Only one data block is installed, with no new GCFIXF header. The checkpoint record still
names stage 0; the one-bit marker is the progress signal for this trial, not
a general multi-stage checkpoint journal. Full-stage GarbageCollect,
multi-stage relocation, and calculator hardware remain unverified. No COM4
was accessed.
