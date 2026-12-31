# GD23 GDBK23 RAM transfer (spent, size guard stopped)

One guarded COM4 handoff deleted only the temporary RAM `GDNEXT`, then
transferred the pinned read-only `GDBK23` program. The final directory guard
expected size 4403, but the calculator reported size 4404 and the controller
stopped without a receipt. Its one-use claim and lock are present; do not
replay the handoff. A fresh passive directory showed the pinned device,
13 Archive entries, and only `GDBK23` type 15 in RAM. A fresh read-only
13-variable export matched the saved baseline.

The exported RAM program has a valid checksum and contains the complete
source-built 4403-byte AppVar, followed by one extra `0x62` byte outside its
declared length. Its export SHA-256 is
`ec0367dabae7e647a79ff32f61c17905c5e707f164f8f4086e715224beeb1a42`.
The size expectation was wrong; the extra byte's origin is unconfirmed.
The calculator owner has been asked to run only the present read-only probe
once and report its result. GD23 flash state remains unverified.

The transfer-only host entry has `PHYSICAL_TRANSFER_ENABLED = True`.
The arming commit did not access COM4; the later physical attempt is recorded
above. The CLI's default invocation is status only. The separate physical output is
`.build/usb-control/gd23-assisted-gdbk23-transfer-2026-12-30-a`; its one-use
lock is `.build/usb-control/GD23-assisted-gdbk23-transfer-one-use-lock.json`.
Both now exist and block replay.

The pre-arm source SHA-256 was
`0014b6f0edbc888c02c3aef0cd4904e3c66bd27ee54dd78ddae781f340dd3706`.
The armed source SHA-256, after CRLF-to-LF normalization, is
`8585a68bba088a666b0d756a406681d470c997e51030a9603eaef5c5791284e4`;
its token-normalized implementation SHA-256 is
`9ecc7f845c067fe229b21e7db430bfdf524a0d5f804b3416cba263a9fda64c16`.
The enabled fake validator SHA-256 is
`bb3fda60ec503dec6a7ea730ebfdfd5bc1ba77549be4755109ad6358727edde8`.
`tools/gd23_assisted_gdbk_transfer_arm.json` pins those values plus the
owner's `GDNEXT 88` screenshot, passive info/directory, failed automatic
claim, and source-built GDBK23 SHA-256. The entry checks the manifest before
creating any new lock.

The exact reviewed token is
`GD23-GDBK23-RAM-ONLY-9ecc7f845c067fe2-bb3fda60ec503dec-0f97a1b34f858735`.
The physical CLI also requires `--port COM4`; a wrong port or token is refused
before constructing a transport. The program contains no screenshot call,
key press, Python run, or flash writer. It performs one exact-name GDNEXT
RAM deletion and one pinned GDBK23 RAM transfer only after fresh identity,
directory, and 13-export gates. Any ambiguity keeps the separate claim and
prevents replay. Success stops at `AWAITING_OWNER_Y_EQUALS`; the owner, not
the host, runs the probe and reports its result.
The enabled fake/no-port suite passed at
`.build/gd23-assisted-transfer-fake-_f8155c4/summary.json` with one RAM
delete, one transfer, 13 exports before and after, and refusal of wrong
identity/directory/export, ambiguous delete/transfer, replay, wrong port,
and wrong token. It did not open COM4. The arm manifest SHA-256 is
`141ece6289044c63ba767ddb2f022d5f5910bd0d0adacc0a7a22af379544e1db`.
