# Corrected-C-bound authenticated fallback setup

`tools/plan_terminal_auth32_corrected.py` builds a fresh **host-only** plan
from the pinned OS 7.1.0.4421 flash. It uses the 32 KiB read-only authenticated
`GCFIXE` verifier and the corrected no-retire-old-E `GCFIXC` data SHA-256
`6c6b783fd46173ab3814e30c65363053d15c6ad16e2259c9c71fbddda3b35bcf`.
The plan is saved at
`.build/terminal-auth32-corrected-plan-c665lp4a/summary.json`.

The E, EVJRNL2, and C target spans are ordered without overlap. The canonical
binding stabilizes with digest
`c42736d77f2ec18b241775798ddce91a5bfec9a63d6892be84507320252cbc7f`.
All 32 KiB of E are covered by the combined-stage guards, and all 43 C stages
have matching two-pass program hashes. Planning runs no guest program.

The guest setup command then ran on a separate fresh
emulator flash. Twenty-nine guarded E stages installed its data and header;
guest programs appended and finalized the OS-wrapped EVJRNL2 record. Each
stage checked an exact target-only persistent change. The resulting Archive
matches the planned source byte for byte; signed images are unchanged. See
`.build/fallback-combined-v2-setup-sjsc7u9q/summary.json`.

```powershell
python tools/validate_fallback_combined_v2_setup_guest.py --plan .build/terminal-auth32-corrected-plan-c665lp4a
```

This checkpoint stops before any replacement-C stage, terminal intent, or
activation. The E verifier is read-only. Automatic recovery and hardware
behavior are not established by this setup.
