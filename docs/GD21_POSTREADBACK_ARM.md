# GD21 read-only receipt arming review

The GD21 postwrite receipt adapter has both physical entry flags set to
`true` for an independent one-use review. **This arming change has not run
the calculator probe.** The separate GD21 writer entry remains spent and
must not be replayed.

The reviewed input is the audited GD21 boundary SHA-256
`d6b3f683c51749fb77971de57488db3e901be785ef447c82a998fcf463fc5e85`
at `GDNEXT 86`. The exact pre-arm adapter source SHA-256 was
`b35337ac8c633e4872d25ac058cbdacb79fe043f639c6935ad3be8bc72a7d7dd`.
The armed adapter source SHA-256, after normalizing CRLF to LF, is
`6943bdfac667d5edcb1a419fcf13e447de3cd6a9646c73815de0c3ff76f405f6`.
Its token-normalized implementation SHA-256 is
`f0cc48d734f3726ec68ac61f1b6f0eabcd1f13f366ff57ce6ebb04d88058c4a2`.
The validated post-GD21 guest image SHA-256 is
`2ce4ebe53f9f3a5ca60ef4a8d740ab6678c350cc327abc5a8e0cb1aff6a3248e`.
`tools/gd21_postreadback_arm.json` pins all of these and the exact one-use
token. The entry rechecks the manifest, armed source, and guest image before
constructing a physical backend.

The exact token is
`GD21-POSTREADBACK-ONE-USE-f0cc48d734f3726e-2ce4ebe53f9f3a5c-d6b3f683c51749fb`.
The CLI also requires `--port COM4`; a wrong port or token refuses before
USB access. Default invocation remains status-only. The one-use physical
output and sibling lock must both be absent at final review, and a fresh
physical preflight must still show `GDNEXT 86`, empty Python RAM, the pinned
identity, and all 13 exported variables unchanged. The read-only probe then
expects source-built `GDBK21 44`. Any timeout or mismatch keeps the one-use
lock/claim for manual reconciliation. The result establishes one 256-byte
block, not raw Archive-header equivalence or later-stage durability.

The enabled-version guest/no-port suite uses a disposable emulator and
invalid port/token controls. It does not execute the correct token on COM4.
It passed at `.build/gd21-readback-entry-guest-557yrd__`: guest `GDNEXT 86`,
`GDBK21 44`, 13 exports, unchanged persistent flash, and retained one-use
claims on timeout, wrong status, wrong block, and backup drift. Wrong port,
wrong token, replay, and status-only controls also passed. The arm manifest
SHA-256 was `a066081a0352a9b47c6337d3df2900c1c7192f4506ce57a529c7a920cdc49b85`.
The final physical decision is separate from this arming commit.
