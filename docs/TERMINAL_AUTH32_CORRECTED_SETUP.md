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

## Full guest lifecycle with the read-only E

The separate `c42736d7…` run at
`.build/fallback-combined-v2-full-jk89h1xx/summary.json` completed 42 guarded
C stage writes and 42 guest journal-slot writes. Stage 20 cold-booted with
its slot erased, then the guest committed the slot without replaying that
stage. The guest wrote both terminal-intent words before the four-byte C
header magic. Each persistent change matched its exact target; signed images
were unchanged, and the final image cold-booted to Home.

A copy of guest-produced slot 41 reached the fallback Home after cold boot
and Reset RAM while old C was retired and new C magic remained erased. See
`.build/fallback-combined-v2-handoff-ojih5y_z/summary.json`. A separate final
copy passed Reset RAM, selected and idle icon checks, Apps-list checks, OS
GarbageCollect, and a second Reset RAM. Both E and C remained active; C
supplied the 18-tile Home before and after GC, and the journal relocated
byte-identically. See
`.build/fallback-combined-v2-full-jk89h1xx/fallback-postflight-v2-id052_92/summary.json`.
This later postflight also confirms the idle icon remains stable after GC.
The saved full-run summary's `stage20_not_replayed: false` was a mislabeled
report field: the validator executed stage 20 once, cold-booted, then committed
its slot without rerunning the stage. The source flag is corrected for future
runs; the saved full-run artifact was not rewritten.

This full run still uses the **read-only** E wrapper. Its digest cannot be
reused for an activation-writing wrapper: changing E changes the canonical
EVJRNL2 binding. Autonomous terminal recovery remains unproven.
