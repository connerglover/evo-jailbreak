# Full journal sequence: terminal boundary

`tools/validate_combined_journal_full_guest.py` attempted one host-driven,
43-stage combined-hook installation with a guarded guest `EVJOUR` commit after
each stage. It used a fresh disposable emulator flash reconstructed from the
pinned source and the byte-identical guest-created journal in the prior
journal-first trial. No calculator or sibling emulator source was changed.

The single run at `.build/journal-full-guest-th09u68z/` committed stages and
slots 0 through 41. Stage 20 completed, cold-booted with its slot erased, and
was recognized as complete before the slot was committed without rerunning
that stage. Stage 41's one-byte old-hook retirement and its slot both passed.
Stage 42 programmed the new header magic and reported `NATIVE 42`, leaving
the new 14,080-byte GCFIXC hook active. The following **slot-42 writer did not
commit**: its Python run showed `RAM Cleared`, logged `resets: 1` and an
undefined instruction at `0x20142300`.

Read-only inspection found zero persistent-byte differences between the
pre-slot flash and the failed slot-42 flash; signed images were unchanged.
`EVJOUR` decoded as 42 completed slots, with slot 42 still all `FF`. The active
hook bytes and all other persistent bytes matched the earlier successful
journal-first hook installation plus exactly those 42 slot tokens. A cold boot
of a copy passed the 18-tile Home RAM check without changing persistent flash.

On separate disposable copies, transferring `J42` and waiting caused no reset;
navigating to its highlighted File Manager entry caused no reset and left the
RAM helper at `0x20142300` unchanged. The smaller read-only `ArchiveLayout`
Python program also ran after activation with no reset or flash change.
These checks localize the observed failure to the final writer invocation;
they do not establish its root cause. The original stopped flash was not
retried. A new terminal protocol must be validated on fresh copies before
claiming all 43 journal commits, GarbageCollect survival of committed slots,
or a one-click installer. Hardware remains untested.
