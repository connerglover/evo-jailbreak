# Activation-bound authenticated fallback setup

`tools/plan_terminal_auth32_corrected.py --activation` uses the dedicated
`prepare_activation()` entry point to rebuild the 32 KiB fallback with a
first-Home activation wrapper and the corrected no-retire-old-E C bytes. It
does not reuse the earlier read-only fallback or journal. The host-only plan
is `.build/terminal-auth32-activation-plan-gzsemtt2/summary.json`.

The E data SHA-256 is
`5ccbf92a1cd4d083388e8315cc8290778e7eb3d48be3dad6ab891b9eb07ce01f`.
The new EVJRNL2 digest is
`404df78412a659ecb0d6d374b61de956a38afc81b4f3fdeea259b901df558307`.
E, journal, and C target spans do not overlap. The planner checks that all
32 KiB of E are guarded, the two-pass stage program hashes agree, and signed
image bytes are unchanged. It executes no guest program.

On a separate fresh emulator flash, the guest setup ran 29 guarded E data/header
stages, then guest-appended and finalized EVJRNL2. Every stage checked exact
target-only persistent changes. The final Archive is byte-identical to the
host planned source and signed images are unchanged. Evidence:
`.build/fallback-combined-v2-setup-gawoxjgd/summary.json`.

```powershell
python tools/validate_fallback_combined_v2_setup_guest.py --plan .build/terminal-auth32-activation-plan-gzsemtt2
```

This is setup evidence only. No replacement-C stage, terminal intent, or
automatic magic write ran in this checkpoint. The activated first-Home path
must be tested from a guest-produced terminal gap before claiming autonomous
recovery. No calculator hardware was used.
