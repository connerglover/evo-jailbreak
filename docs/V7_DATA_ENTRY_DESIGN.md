# One-stage GD14–47 entry design

The armed GD13 entry remains pinned and unchanged. Later data blocks need a
separate stage-indexed entry that accepts exactly one reviewed predecessor at
a time. `tools/validate_v7_data_entry_design.py` is a read-only gate for that
design; it has no port argument, writer, or claim creation. Its current GD14
pin points to the audited physical GD13 boundary
`59173ac4f2808a02d4030e7a6234ecb5f3f058e142fb97dd263ed30890febb5a`.
Stages without a reviewed pin refuse.

## Entry contract

For a reviewed stage `n` from 14 through 47, the future entry should:

1. Revalidate the exact `GD(n-1)` boundary and its screenshot, USB event,
   claim, marker, identity, and 13-export chain using
   `run_v7_after_gd12_offline.reviewed_parent(n)`.
2. Independently rebuild the `GDBKnn` read-only probe, then match its hash and
   the packaged `GDnn` writer hash to a stage-specific reviewed pin. Confirm
   that stage `n` is a 256-byte data stage in the v7 manifest.
3. Refuse if either the fixed output directory or a separate fixed entry lock
   exists. Atomically create and flush the entry lock before constructing a
   physical backend. Use `<stage_output(n)>/claim.json` and
   `<stage_output(n)>/evidence/stage-marker.json` as two more one-use records.
   Deleting just one cannot permit replay.
4. Require the pinned device identity, empty RAM Python directory, and 13
   matching Archive exports. Capture fresh `GDNEXT = n + 64` and `GDBKnn 42`
   screenshots through the selected-screen USB path. Check OCR, hashes,
   transport event order, and RAM cleanup after each probe.
5. Recheck identity, exports, parent, program hashes, and probe age (at most
   300 seconds) immediately before the writer. Flush the claim and marker
   before making **one** GDnn writer call. Require a fresh `NATIVE 42`
   screenshot, clean the named RAM program, then require
   `GDNEXT = n + 65`, 13 exports, and a clean RAM directory.
6. Write a stage-bound boundary certificate only after the postflight and
   ordered transport events pass. A timeout, missing screenshot, reset, or
   unexpected result leaves lock, claim, and marker in place. The entry must
   never retry the writer automatically.

The entry should have separate physical entry and writer flags, both off by
default, plus a stage-specific arm token tied to reviewed source hashes. The
only default CLI behavior should be read-only status. A guest adapter should
exercise the same entry with disposable flash and forbidden physical serial
functions, including wrong parent, wrong token, stale probe, changed backup,
replay, and ambiguous-writer claim retention. Once GD14 has such a guest
proof and independent review, only GD14 can be armed. GD15–47 remain closed
until their own predecessor certificates and artifacts are reviewed.

An ambiguous physical stage needs read-only `GDNEXT`, `GDBKnn`, Archive export,
and transport evidence reconciliation. No observation by itself clears the
one-use claim or authorizes a second writer attempt.

## Current check

`python tools/validate_v7_data_entry_design.py` checks the GD13 boundary,
source-generated GD14 probe and writer pins, free fixed GD14 paths, and
negative cases for unreviewed stages and a wrong parent. It does not test a
physical entry or open COM4. The offline GD14 stage protocol and guest flash
checks are separate evidence; this design gate does not replace them.
