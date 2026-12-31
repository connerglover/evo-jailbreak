# Combined Home icons and installer resume: emulator checkpoint

`tools/build_evop_home_auto_guest.py` builds one 14,080-byte guest GCFIXC
record with the Archive EVIC icon loader, a 748-byte Home18 SysTick callback,
and an 844-byte prompt helper in the final 1,024-byte bank. The helper looks
for a 2,520-byte `EVCOMP` carrier. Its entry remains at header minus 255.
The physical GCFIXC builder and its pinned data SHA-256 are unchanged.

`tools/validate_evop_home_auto_guest.py` starts from copied emulator flash,
host-seeds that record, transfers `COLTOG`, `NEWTEST`, `EVOMENU`, two EVIC
icons, the registry, checkpoint, and carrier with guest USB, then exercises
Home and Reset RAM. The first three full trials passed exact selected and idle
icon pixels and both program launches before reset, but did not run GD00
afterward. The guest menu found `EVCOMP`; its `load_program()` then compared
the installer's CRC against the first user App's registry CRC and returned
Home. The guest-only installer route now skips that unrelated registry check
while retaining the EVOP container CRC and the carrier's checkpoint and hook
guards.

The corrected combined run at `.build/evop-home-auto-kfwrl4a2/summary.json`
passed exact selected and idle artwork and both example launches before and
after Reset RAM. Reset RAM automatically opened `EVCOMP`, wrote the exact
first 256 bytes of GD00, and completed the one-use `EVRST` marker. The signed
image span was unchanged. This is a host-seeded, one-stage emulator proof;
the 14,080-byte combined hook has not been installed through guarded guest
stages or run on calculator hardware.

The experimental menu override is compiled only with
`EVO_AUTO_EVCOMP_GUEST`; it has no physical deployment mode. The combined
run has not yet covered icon replacement or a multi-stage interruption.

## GarbageCollect boundary

The extended combined validator attempts OS GarbageCollect after GD00. Its
`.build/evop-home-auto-xf4mv5id/` run reset RAM during compaction, displayed
`RAM Cleared`, and left an invalid Archive header at `0xfa6770`. The emulator
logged `NOCP` on erased instruction bytes at `0x00faa600`. A separate copied
flash control at `.build/probe-combined-gc-before/` used the same 14,080-byte
hook with the one-use marker completed and GD00's target still erased. It
also reset during GarbageCollect and left an invalid Archive header at
`0xfa6778`. This isolates the failure from the staged GD00 bytes. The exact
hook data SHA-256 in that pre-stage control was
`3495f9fbd69b55cf67decd5df716962182158aa097f46d70865822129ea21b50`.

The failure came from the combined SysTick callback calling its prompt helper
directly in Archive flash while GarbageCollect moved that flash. The guest-only
hook now copies the helper's final 1,024-byte bank to RAM at `0x20142000`
before enabling the RAM SysTick vector, and calls its Thumb entry at
`0x20142301`. The tick, provider, and icon loader remain RAM resident.

The corrected combined run at `.build/evop-home-auto-t9qzk81l/summary.json`
passed automatic GD00 after Reset RAM, exact selected and idle icon art and
both example launches before and after GarbageCollect, Apps-list access, and
a final cold boot. GarbageCollect logged zero resets; active Archive payload
hashes and signed images remained unchanged. The combined hook is still
**host-seeded on copied emulator flash**. Its 14,080-byte guarded guest
installer, calculator hardware, icon replacement during this combined run,
and a full multi-stage self-resuming installer remain unverified. Keep the
physical package unchanged.
