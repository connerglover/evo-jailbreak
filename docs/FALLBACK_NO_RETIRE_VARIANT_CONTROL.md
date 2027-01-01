# Fallback selector regression and bounded C variant

The fresh guest-installed `GCFIXE` + `EVJRNL2` + replacement `GCFIXC` image
passed activation and cold boot. GarbageCollect preserved every active record
and the signed image, but the next cold boot selected fallback E's 17-tile Home
instead of C's 18-tile Home. The stopped postflight is
`.build/fallback-combined-v2-full-w3ynnfrk/fallback-postflight-v2-w94ksuvy/`.

The old C builder enabled `EVO_GC_RETIRE_OLD_GCFIXE` with a fixed old-E prefix
fingerprint. Before GC, the first E record is already retired, so that scan
exits. GC removes it; the first E record is then the active new fallback with
different bytes, and the scan exits before C registers its Home tiles. This
explains why all active Archive hashes match while Home selection changes.

Two **host-seeded** controls on separate copies isolate the behavior:

- `tools/probe_fallback_e_retired_selector.py` changed only the new E status
  byte to retired. C's 18-tile Home and the fixed Apps list then worked both
  before and after GC. Evidence:
  `.build/fallback-e-retired-selector-wk6bmwkw/summary.json`.
- `tools/probe_fallback_c_no_retire_variant.py` replaced only active C's data
  with a freshly built variant that omits the old-E retirement path. It left E
  active. C's 18-tile Home and Apps list worked on both pre-GC and post-GC
  images. The validator asserts the 18-tile count, C grid, and fixed Apps-list
  screen in both cases. Evidence:
  `.build/fallback-c-no-retire-jk45ejrt/summary.json`.

The variant has the same 14,080-byte data length and header, with data SHA-256
`6c6b783fd46173ab3814e30c65363053d15c6ad16e2259c9c71fbddda3b35bcf`.
The builder's default output remains byte-identical to the pinned old hook.

These controls do not install the variant in a guest. Replacing C data on the
host invalidates the existing journal binding; a valid installation requires
a new manifest, journal digest, guarded stages, terminal writer, and complete
guest/post-GC test. No hardware behavior is established.

## Fresh variant binding and guest setup

The host planner accepted the no-retire C bytes and rebuilt all 43 guarded
stages in the same nonoverlapping E/journal/C geometry. Its new v2 journal
digest is `b2921d935cee2ef7849a237c0948d335790bb4882d4c95b1f3458d152359f7b9`;
the saved host plan is `.build/fallback-combined-v2-plan-m4uqy_r7/summary.json`.
The planner copied the exact variant data and header into that plan, so later
stages bind to those bytes rather than the earlier C fixture.

On a fresh emulator copy, the 13 guarded fallback E stages ran, followed by a
guest append and finalization of the newly bound `EVJRNL2` record. The
persistent Archive matched the host plan byte-for-byte and signed bytes stayed
unchanged. That setup is saved at
`.build/fallback-combined-v2-setup-klapx407/summary.json`.

The fresh bound variant then completed all 42 guarded C stages and slots,
followed by the two terminal-intent words and C header magic as guest writes.
The exact-write run is saved at
`.build/fallback-combined-v2-full-o9_601ng/summary.json`; the postflight is
`.build/fallback-combined-v2-full-o9_601ng/fallback-postflight-v2-o0uaczqx/summary.json`.
At the guest-produced stage-41 gap, a separate cold boot and Reset RAM copy
selected fallback E with old C retired and new C magic erased; see
`.build/fallback-combined-v2-handoff-fa6isjq4/summary.json`.
On a disposable copy, Reset RAM, selected and idle icons, the Apps list,
GarbageCollect, and a second Reset RAM passed. C supplied the 18-tile Home
before and after GC while E stayed active. Active Archive payloads, the
relocated journal record, and signed images were preserved.

An earlier variant attempt stopped after six slots when its agent reached a
usage limit. No process remained running; the fresh run above used a separate
image and left that partial trial untouched. The variant remains an
emulator-only host-driven installation. The 12 KiB fallback does not yet
authenticate journal intent or resume activation autonomously.
