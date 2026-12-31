# Transferable Reset RAM prompt hook: guest result

`python tools/validate_v7_prompt_queue_hook_guest.py` starts from the pinned
OS 7.1.0.4421 E/C flash fixture. It builds a 6,400-byte `GCFIXC` replacement,
transfers its guarded Archive stages through guest USB/Python, and invokes the
one-use `RSTONCE` request. The hook checks the registered UI listener, input
queue, active Archive record, consumed `EVRST` marker, and a rendered green
pixel in the OS **RAM Cleared** prompt before queueing Enter.

The completed disposable guest run is
`.build/v7-prompt-hook-install-tocdwyr5/summary.json`:

- All 25 non-erased stages returned `NATIVE 42`. Stage 26 retires the old
  `GCFIXC` before stage 27 activates the new one. A prior activation-first
  trial left two active records and guest USB returned `Remote("BZ")` on the
  next transfer. That failed flash is preserved at
  `.build/v7-prompt-hook-install-thoxu2tt/working.flash`.
- The native request caused exactly one Reset RAM. With no subsequent key
  input, the screen reached the Home grid (`a9e46f...82c1`). Replaying the
  request returned `NATIVE 49` and caused no reset. An ordinary cold boot
  also reached the Home grid with zero resets.
- The signed image region and all 13 user Archive records retained their
  hashes through installation and the reset.

`validate_resident_gc_final_gc.py` then passed GarbageCollect, the Apps list
before and after compaction, and cold Home from this fixture. Evidence:
`.build/resident-gc-final-gc-9flg80lx/summary.json`. All 21 active Archive
record hashes and signed bytes were retained. An OS menu Reset RAM after GC
caused one reset and reached Home without a key; its disposable flash is in
`.build/prompt-queue-hook-gc-reset/`. The pinned repeatable check is
`python tools/validate_v7_prompt_queue_gc_reset_guest.py`; its cold follow-up
also reached Home with zero resets and unchanged active records. Evidence:
`.build/v7-prompt-gc-reset-m7sknias/summary.json`.

Two guest failures shaped the guards. The first helper queued Enter during
ordinary cold startup and left the Calculator screen; its evidence is under
`.build/v7-prompt-hook-install-usvp52ni/` and
`.build/prompt-guard-diff/`. Waiting for the rendered prompt pixel removed
that false positive in the later cold control. The next version called the
old XIP helper address during GC after Archive moved; it took a NOCP fault
and reset. That fixture is `.build/v7-prompt-hook-install-zkz8q8m5/`, with
the GC failure in `.build/resident-gc-final-gc-foe9zp_o/`. The current tick
checks that the helper's first byte is present before calling it and fits
the existing 640-byte copied slot.

This is **emulator evidence only**. The framebuffer address/color and helper
lifetime have not been verified on hardware. The hook dismisses later Reset
RAM prompts too while `EVRST` remains consumed; a durable completion state
and archived-controller auto-resume are not implemented. Do not transfer this
candidate to a calculator as an installer package.
