# Authenticated first-Home activation control

`tools/probe_terminal_authenticated_activation.py` tests a host-seeded,
disposable OS 7.1.0.4421 image. Its 32 KiB fallback E authenticates the
`EVJRNL2` binding and all 43 tokens before a RAM Home wrapper calls the OS
flash routine for **only the four-byte replacement C header magic**. The
builder rebinds the journal around the activation wrapper. This fixture uses
the older C data from the read-only verifier trial, not the corrected
no-retire-old-E C package.

The passing run is `.build/terminal-auth-activation-le_p3alb/summary.json`.
Before permitting the write, the validator stops at the OS flash routine and
checks its registers: target is the measured C header `0x00fa1de8`, length is
four, the aligned RAM source contains `0x23455432`, and the target is erased.
Continuing that paused guest changes exactly those four persistent bytes,
with no guest reset or signed-image change. A new cold boot reaches C's
18-tile Home. Tampered token and bad binding controls return `0xb5` and
`0xb4`, respectively, without any persistent write or reset.

Two stopped controls explain why the breakpoint gate matters:

- `.build/terminal-auth-activation-znxggver/` copied only 23 words of a
  104-byte wrapper. The emulator cleared RAM before reaching the flash call;
  C magic stayed erased.
- `.build/terminal-auth-activation-entry-618gii7f/` copied 28 words, but an
  address-calculation error would have passed `0xff05d918` as the target. The
  breakpoint stopped it before any write. The corrected wrapper passed the
  target, source, and length gate on a fresh image.

The activation code remains a fixture-specific prototype. The E record and
terminal intent were host-seeded, so this does not prove a guest-installed
one-click recovery path. The corrected C package requires its own binding and
full guest install before this callback can be integrated. No physical
calculator or sibling emulator source was changed.

The CLI's optional `--hook-dir` rebuilt that binding for the corrected
no-retire-old-E C data (`6c6b783f...`). Its separate host-seeded run at
`.build/terminal-auth-activation-x7s8rz0u/summary.json` passed the same
breakpoint, exact four-byte write, no-write refusal, and 18-tile cold Home
checks. It still does not replace a guarded guest install or test GC of this
32 KiB fallback package.

This corrected-C activation fixture has EVJRNL2 digest `404df784...`; the
guest-installed read-only E setup in `docs/TERMINAL_AUTH32_CORRECTED_SETUP.md`
has digest `c42736d7...`. Both use the same C SHA-256 and E/J/C addresses.
The activation fixture copies 28 wrapper words and includes the magic writer;
the guest setup copies 23 read-only words. The canonical binding includes the
required full-E span fingerprint, which is `0x1eb71279` for the activation E
and `0x243b0fc4` for the guest-installed read-only E. Their E data and journal
bytes are therefore different. The host-seeded activation control does not
activate or validate the guest-installed setup.

`prepare_activation(output, hook_dir=...)` selects the 28-word writer and
rebinds E plus EVJRNL2 together. The default `prepare()` remains read-only.
Any final guest planner must install this activation-bound E and its matching
journal on a fresh source and verify exact bytes before testing first Home.
