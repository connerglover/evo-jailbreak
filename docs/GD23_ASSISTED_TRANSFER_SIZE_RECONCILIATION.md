# GD23 RAM transfer size reconciliation

The one-use GDBK23 transfer ended after the directory check because the
candidate predicted 4,403 bytes and the calculator reported 4,404. Its
separate lock and claim remain spent; there is no transfer receipt and the
program must not be sent again through that entry.

The pinned source file is 4,423 raw bytes with 44 CRLF endings. The pinned USB
client reads it as text, normalizing those endings, and builds a 4,403-byte
AppVar. A later read-only export of the calculator's sole RAM Python variable
is a valid-checksum type-15 CBOR object with a 4,404-byte data field. Bytes
0–4,402 match that source-built AppVar exactly; the extra final byte is
`0x62`. The exported file SHA-256 is
`ec0367dabae7e647a79ff32f61c17905c5e707f164f8f4086e715224beeb1a42`.
This extra byte is an observed device/export behavior, not an established
general format rule. It does not prove that the program runs correctly.

`python tools/verify_gd23_assisted_transfer_export.py` checks the saved
one-use claim and lock, source hash, exported CBOR/checksum/data, identity,
directory delta, and all 13 saved pre-transfer Archive exports. Its
`--self-test` refuses a modified export and a changed source. It is offline
and does not open USB. The later 13 live post-transfer Archive exports and any
manual GDBK23 result require separate evidence; this verifier does not claim
either one.
