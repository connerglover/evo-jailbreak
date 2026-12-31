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
run has not yet covered GarbageCollect, icon replacement, or a multi-stage
interruption. Keep the physical package unchanged.
