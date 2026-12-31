# Boot-time EVOP continuation: bounded emulator proof

The new source-built GCFIXC candidate calls an 844-byte helper from SysTick.
Its entry stays at `header - 255`, while the body lives earlier in a 1,024-byte
bank. After a consumed EVRST marker and the OS RAM-cleared prompt, the helper
queues prompt acknowledgement. On Home it scans Archive for exactly one active
EVCOMP Python carrier and queues four Down events and Enter once. The existing
EVOP runner opens that carrier; its foreground callback verifies the full
7,168-byte GCFIXC data hash and EVRST shape before clearing EVRST's completion
bit. The boot helper checks EVCOMP name, type, and length, not its full hash.

## Reproduce the measured boundary

Build a fresh package with `python tools/build_v7_auto_evop_hook_guest.py
.build/<new-directory>`. The pinned trial used source flash SHA-256
`e40fd609ac71a5ec647d2891e7d2032f8036b496cc4908831a14dd6acab8e799`,
hook data SHA-256 `f1c9f807c6237e9077450b31486a9b462b0f1a1b3ee00c23eca8c4ac2dcc2bf8`,
and EVCOMP carrier SHA-256 `7a520c0ab30e29fd26240dfc66a65a8be34da6218040dd82d2774eed4c499997`.
The trial's validator pins `.build/v7-auto-evop-candidate-c`; generated files
are disposable and ignored by Git.
For a different archived controller, the guest builder accepts
`--carrier-length N` for a word-aligned 1,024–8,192-byte record. The default
1,340-byte build retains the pinned hook hash above. A 2,284-byte trial built
an 844-byte helper whose Archive length check was disassembled at the new
value; this parameter does not bind the carrier's contents.

Run `python tools/probe_v7_auto_evop_boot_guest.py` for the consumed marker,
then `python tools/probe_v7_auto_evop_boot_guest.py --leave-marker-unconsumed`
for the negative control. Both copy the source flash before emulation. The
hook is host-seeded into that copy; EVCOMP is transferred through the guest USB
path and the guest OS Reset RAM menu is used. Neither command opens a physical
USB port or writes calculator hardware.

The same default hook image passed a separate
[stage-by-stage guest installation](V7_AUTO_EVOP_GUEST_INSTALL.md). That test
stops at the installed record; this boot test starts from host-seeded bytes.

The positive trial in `.build/v7-auto-evop-boot-3_p5yii1` produced the green
EVCOMP screen without any post-reset key input. EVRST changed only its ASCII
`0` byte to a space in persistent Archive. The 13 original user records and
six other active records retained their hashes, signed images were unchanged,
and a later cold boot returned to Home without another Archive write. The
negative trial in `.build/v7-auto-evop-boot-3igurngv` left EVRST at ASCII `1`
and remained on the RAM-cleared prompt; persistent Archive was unchanged.

## Limit

This verifies a boot callback can launch a foreground EVOP carrier after Reset
RAM in a disposable emulator fixture. It does not prove the 31 guarded hook
installation stages transfer successfully, nor that the carrier executes a GD
installer stage. The helper's metadata gate leaves a substitution risk: a
different active EVCOMP record with the same type and size could be opened.
The foreground payload independently pins the GCFIXC data hash before its
single flash-bit write. A physical package needs a stronger carrier binding
and guest-installed hook lifecycle validation before hardware consideration.

During diagnosis an emulator command was accidentally aimed at the ignored
source fixture. The source fixture was restored from a second copy with the
exact pinned SHA-256 before the successful trials. All subsequent emulator
commands used fresh copied flash paths.
