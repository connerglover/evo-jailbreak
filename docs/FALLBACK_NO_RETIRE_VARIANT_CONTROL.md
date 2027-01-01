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
