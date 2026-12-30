# v6 wrapper transfer pauses

`python tools/validate_resident_v6_wrapper_resume.py` tests the v6 grouped
follow-up on disposable emulator flash. It checks the pinned wrapper package,
transfers EVSA through EVSD in order, and pauses after each completed transfer.
At each pause it cold boots the emulator, confirms Home without a reset or
Archive change, sends the remaining wrappers, and compares the final Archive
and signed images with the canonical completed fixture.
After EVSD, it also runs the OS Reset RAM control before sending EVCKPA.

All four pauses passed. Evidence is in the ignored `summary.json` and send,
boot, reset, and flash files under `.build/resident-v6-wrapper-resume-*/`.
The lowest checked free span still had 9,631,164 bytes above
the Archive floor, including space for the remaining wrappers and the 6,188
byte GCFIXC record.

`cargo build --release --bin emu_torn_native_transfer` builds an emulator-only
sender. `python tools/validate_resident_v6_torn_transfer.py` then cancels EVSC
after an acknowledged 900-byte data packet, and cancels EVCKPA after its
single data packet but before Kermit's finish packets. In both disposable
cases, the canceled transfer left Archive and signed images unchanged, cold
Home had zero resets, and a full wrapper retry reproduced the canonical final
Archive and signed images. The test writes evidence under ignored
`.build/resident-v6-torn-transfer-verified/`. The EVSC stop acknowledged
900 of 15,231 bytes; the EVCKPA stop acknowledged its 192 data bytes but
omitted the finish packets.

These checks cover completed-transfer pauses and two host-canceled emulator
transfers. The cancellation occurs at a Kermit callback boundary; it does not
model a cable pull at an arbitrary USB token or a sudden guest reset during a
flash write. The emulator transport has no measured physical RAM capacity, so
it cannot validate WebTILP transfer resets from RAM pressure. The v6 hardware
transfer gate remains disabled. A fresh physical Archive check and backup
review remain necessary before any calculator-side write.
