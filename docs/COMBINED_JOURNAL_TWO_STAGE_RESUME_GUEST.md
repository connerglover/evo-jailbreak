# Two-stage journal resume: emulator checkpoint

`tools/validate_combined_journal_two_stage_resume_guest.py` joins real
calculator-side hook stages with real `EVJOUR` slot writes on disposable
OS 7.1.0.4421 emulator flash. It never opens a physical USB port.

The trial begins with a **host-reconstructed** pre-stage flash: the pinned
source plus the byte-identical `EVJOUR` record saved from the successful
guest-created journal-first install. Reapplying the saved 43 stage writes to
that reconstruction reproduces every persistent byte of the previous guest
result. Emulator activity also changes lower nonpersistent flash bytes, so
the reconstruction is not claimed to be a guest-created pre-stage snapshot.

The run at `.build/journal-two-stage-yfghiqtd/summary.json` verified:

| Step | Guest and flash result |
| --- | --- |
| Stage 0 | `NATIVE 42`; exactly its target bytes changed |
| Slot 0 | `JSTEP 42`; exactly eight journal bytes changed |
| Stage 1 | `NATIVE 42`; exactly its target bytes changed, with slot 1 erased |
| Cold restart | Old 17-tile Home hook loaded; stage 1 remained complete |
| Resume | Host readback classified stage 1 complete and uncommitted; slot 1 returned `JSTEP 42` without rerunning stage 1 |
| Refusals | Wrong digest and stale journal address returned `JSTEP 46` and changed no persistent bytes |

The two stage programs were SHA-256 checked against the final journal-first
manifest. The host journal parser accepted both committed slots, and the OS
still listed `EVJOUR` after a final cold boot. Signed image bytes were
unchanged. The slot builder now accepts a guarded `slot_index`; its default
remains slot zero.

Run `python tools/validate_combined_journal_two_stage_resume_guest.py` from
the repo root when the pinned local fixtures, emulator binaries, and authorized
OS bundle are available.

This is a **host-driven two-stage** interruption control. It does not run all
43 stages with journal commits, trigger Reset RAM mid-install, recover from
GarbageCollect during partial installation, or provide an on-calculator
one-click controller. No physical calculator was tested.
