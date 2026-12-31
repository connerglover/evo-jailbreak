# GD23 read-only reconciliation (spent, incomplete)

One supervised read-only COM4 attempt verified and saved all 13 baseline
Archive exports. It then recorded `before_transfer` for `GDNEXT`, but USB
failed during the File Manager selection screenshot. There is no
`before_run`, result screenshot, `GDBK23` transfer, or reconciliation receipt.
Its separate one-use claim and lock exist and must not be replayed. The
original GD23 claim, marker, lock, event log, and RAM-cleanup receipt retain
their pinned hashes. The GD23 block remains unverified.

The independent audit accepted the one-use exact-name RAM cleanup receipt.
The cleanup boundary is SHA-256
`be783a8018baa8a61423dc914b4ca68a27d7c324dcd410b159119eadd14e5825`,
the cleanup intent is
`09fc800a47d7bfe3ffe7fc775681eefba13656251b3eb25689fab9e62468389c`,
and its after-directory is
`bbe27206caea2121e58bba6be1472b105342a4fd5cfa2309670865e84d874501`.
The armed adapter verifies this exact receipt, its clean 13-Archive-variable
directory, unchanged original GD23 claim evidence, and source package before
creating a **separate** reconciliation lock. The original GD23 stage remains
`AWAITING_READBACK`.

Both physical flags in `tools/run_gd23_reconciliation_physical_entry.py` are
`True` for independent review. **No physical reconciliation probe has been
run by this arming change.** The reviewed pre-arm adapter SHA-256 was
`120a09d80b7f231bb661ba6e297e33eaab47594562bba89289ea39630d079ded`.
The armed source SHA-256 is
`84349877083e70a414bdf2c3bf2910bab82cd273275a3057ea7573670ccdf8fc`,
its token-normalized implementation SHA-256 is
`66ecc8693175fcb8a0d9a74d24eadf369b88be739a76e4711ed6f5e1336563a6`,
and the guest validator SHA-256 is
`f02c5cb805e21579f431b134ad19e7c3ba2e02d1f4246df36babc9d84e1899e5`.
`tools/gd23_reconciliation_arm.json` pins these with the guest flash SHA-256
`f4204269dd8816111f0b9864333404959eee4fcd03d08998e551669895c36f3e`.
The entry rechecks the manifest and source hashes before creating a backend.

The exact one-use token is
`GD23-RECONCILE-READONLY-66ecc8693175fcb8-f02c5cb805e21579-be783a8018baa8a6`.
The CLI also requires `--port COM4`; wrong port or wrong token refuses before
USB access. Default invocation is status only. Final review must recheck
that the separate `GD23-reconciliation` output and one-use lock are absent.

If independently approved for execution, the adapter must freshly verify
device identity, empty Python RAM, and all 13 baseline Archive exports,
then capture source-built `GDNEXT 88` and `GDBK23 44` screenshots/events and
repeat the identity and export checks. It has no writer method, never replays
GD23, and does not create the original GD23 boundary. Any ambiguity keeps
the separate reconciliation claim for manual review. A result would prove
only the named block readback and status, not all raw Archive headers.
The enabled-version guest/no-port suite passed at
`.build/gd23-reconcile-entry-guest-1xkn82zl/summary.json`: `GDNEXT 88`,
`GDBK23 44`, 13 exports, unchanged persistent flash, retained claims for
timeout/status/block/export drift, replay refusal, and wrong-port/token CLI
refusal. It did not execute the correct token on COM4. The arm manifest
SHA-256 is `465a075596b6b5adf69f868b260c91a44595361dba97bbfe328bf9abd48177c5`.
