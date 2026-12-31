# Combined Home icons and installer resume: emulator checkpoint

`tools/build_evop_home_auto_guest.py` builds one 14,080-byte guest GCFIXC
record with the Archive EVIC icon loader, a 748-byte Home18 SysTick callback,
and an 844-byte prompt helper in the final 1,024-byte bank. The helper looks
for a 2,520-byte `EVCOMP` carrier. Its entry remains at header minus 255.
The physical GCFIXC builder and its pinned data SHA-256 are unchanged.

`tools/validate_evop_home_auto_guest.py` starts from copied emulator flash,
host-seeds that record, transfers `COLTOG`, `NEWTEST`, `EVOMENU`, two EVIC
icons, the registry, checkpoint, and carrier with guest USB, then exercises
Home and Reset RAM. The first two full trials passed exact selected and idle
icon pixels and both program launches before reset. The third trial at
`.build/evop-home-auto-8ddcag_d/` also passed those checks and reached the
automatic Home launch path after Reset RAM, but did **not** run GD00: the
`EVRST` marker stayed `0` and the target bytes stayed erased. The screenshot
`combined-auto-auto.png` shows Home. The validator therefore exits with
`carrier did not auto-open after Reset RAM`; this combined variant is **not a
working installer**.

The standalone 2,520-byte carrier and runtime icon variants have separate
passing tests. The combined Home18 menu changes the launch path used by the
one-stage test, so those independent results cannot be treated as a combined
pass. The experimental menu override is compiled only with
`EVO_AUTO_EVCOMP_GUEST`; it has no physical deployment mode. Next diagnosis
must establish whether the Home launch reaches that override and whether it
loads `EVCOMP` before changing any calculator package.
