# GD21 physical readback entry candidate

`tools/run_gd21_postreadback_physical_entry.py` adds a separate read-only
physical adapter for the GD21 postwrite block check. Its two gates,
`PHYSICAL_ENTRY_ENABLED` and `PHYSICAL_READBACK_ENABLED`, are both **false**.
Default invocation prints status without opening a port. An explicit COM4
path also needs the exact one-use token and both gates, so the current code
cannot contact the calculator through that path.

The adapter reuses the reviewed USB stage backend for live device identity,
empty Python RAM, and 13 visible Archive exports before and after the probes.
That backend checks each export's size, SHA-256, and USB checksum against the
saved physical baseline. Its read-only probes use the pinned `GDNEXT` and
source-built `GDBK21` programs. Fresh OCR-verified screenshots must show
`GDNEXT 86`, then `GDBLOCK 44`; the USB transfer/run/capture events, timing,
program hashes, and Python RAM cleanup are checked. The entry is bound to
the independently audited GD21 boundary SHA-256
`d6b3f683c51749fb77971de57488db3e901be785ef447c82a998fcf463fc5e85`.

A separate sibling lock and output claim are flushed before constructing the
live backend or transferring either probe. A timeout, unexpected screen,
changed export, or failed cleanup leaves them in place. The entry has no
writer call and never retries automatically. Its fixed output and lock are
separate from the completed GD21 writer entry. A later stage or a calculator
currently showing a status other than `GDNEXT 86` must refuse this receipt.

`tools/validate_gd21_postreadback_physical_entry_guest.py` exercises the
same protocol through an injected disposable guest backend. It checks
success, unchanged persistent flash, timeout/status/block/backup refusal,
replay refusal, wrong port/token under temporarily enabled flags, and the
disabled COM4 CLI. The guest models physical identity and exports; it does
not verify real USB timing or perform a physical readback. A complete block
probe does not prove the full raw Archive header chain or D/E migration.
Evidence: `.build/gd21-readback-entry-guest-unrnorp6/summary.json`.
