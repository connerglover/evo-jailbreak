# v6 wrapper transfer pauses

`python tools/validate_resident_v6_wrapper_resume.py` tests the v6 grouped
follow-up on disposable emulator flash. It checks the pinned wrapper package,
transfers EVSA through EVSD in order, and pauses after each completed transfer.
At each pause it cold boots the emulator, confirms Home without a reset or
Archive change, sends the remaining wrappers, and compares the final Archive
and signed images with the canonical completed fixture.

All four pauses passed. Evidence is in ignored
`.build/resident-v6-wrapper-resume-sdf528bk/summary.json` and its send, boot,
and flash files. The lowest checked free span still had 9,631,164 bytes above
the Archive floor, including space for the remaining wrappers and the 6,188
byte GCFIXC record.

This check covers only pauses **between completed wrapper transfers**. It does
not simulate a torn USB transfer, an unexpected RAM clear during transfer, or
the physical calculator's RAM capacity. The v6 hardware transfer gate remains
disabled. A fresh physical Archive check and backup review remain necessary
before any calculator-side write.
