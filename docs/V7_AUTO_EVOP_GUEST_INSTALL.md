# Guarded auto-EVOP hook installation in the guest

`python tools/validate_v7_auto_evop_install_guest.py` starts from a fresh copy
of the pinned pre-upgrade emulator flash. It sends and runs every nonempty
stage from the source-built 7,168-byte GCFIXC candidate through the guest
Python app. Data slots 4 and 5 are all erased bytes and have no writer; the
29 actual stages are indices 0–3 and 6–30.
If the selected ignored `.build` package is absent, the validator rebuilds
it from the pinned source fixture and checks its hashes before guest transfer.

For each stage the validator checks the pinned program hash, unchanged
persistent flash after RAM transfer, the expected native result, zero resets,
and an exact byte boundary after execution. It checks the entire signed span
each time. The final active GCFIXC record and persistent flash match a
separately constructed host fixture byte for byte. Evidence is in ignored
`.build/v7-auto-evop-install-mg86m0x4/summary.json` for the corrected stage-zero
package.
A separate cold boot from a copy of that guest-installed flash returned the
expected Home screenshot SHA-256
`a9e46fe62a7024878c4efe26ccd08f247e0ab0c06e2983e6d41504fce91b8e44`
with zero resets; the signed and Archive flash spans were unchanged. The
emulator's trailing flash-file metadata changed, so whole-file SHA-256 is not
the persistence check.

The same validator accepts `--stage-resume-2520` for the 2,520-byte carrier
variant. All 29 stages passed in
`.build/v7-auto-evop-install-r214xqal/summary.json`; the resulting persistent
flash matched its host fixture and signed bytes were unchanged. That installed
flash then served as the input to the [single-stage Reset RAM test](V7_SINGLE_STAGE_RESUME_GUEST.md),
which resumed one guarded GD data block. The default 1,340-byte carrier
variant and the 2,520-byte stage-resume variant are distinct hook builds.
Both are tied to one emulator Archive layout and have no physical transfer
path.

## Interrupted first block

Stage zero now fingerprints the erased suffix **after** its 256-byte target.
The stage's own word-prefix check handles its target, so an interrupted
complete-word prefix can resume. The earlier whole-target preflight refused
such a prefix before reaching that check.
`python tools/validate_v7_auto_evop_stage0_resume_guest.py` checked a
64-byte prefix, a conflicting target word, an occupied byte deeper in the
reserved span, and an already complete block on disposable guest flash.
Only the partial-prefix case wrote remaining target bytes; none reset or
changed signed flash. Evidence:
`.build/v7-auto-evop-stage0-z9ey4jxq/summary.json`.
