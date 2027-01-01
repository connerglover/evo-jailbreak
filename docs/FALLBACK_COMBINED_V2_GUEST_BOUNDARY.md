# Guest-installed fallback and combined hook: GC boundary

The distinct layout plan and 13-stage fallback/journal setup are documented in
`FALLBACK_COMBINED_V2_PLAN.md`. The replacement C trial began on a copy of that
guest setup. It first stopped after C stage 20 because the validation script
called the slot helper with Home-navigation arguments, causing a Python
`TypeError`. The saved flash at
`.build/fallback-combined-v2-full-zq_v9hau/working.flash` had stage 20 complete,
slot 20 erased, and a successful cold boot; the error was in the harness.

The validator checked that stopped image byte-for-byte, copied it into
`.build/fallback-combined-v2-full-w3ynnfrk/`, and resumed at slot 20 without
running stage 20 again. Across the lineage, C stages and slots 0–41 were guest
writes, followed by the two v2 terminal intent words and final C header magic.
Every write stayed inside its intended Archive span. The new C cold-booted to
18-tile Home with fallback E still active; `EVJOUR` was visible in the OS
directory. Evidence is in that continuation's `summary.json`.

Before terminal intent, a separate copy of the guest-written slot-41 image
confirmed the actual handoff: old C retired, new C magic erased, E active, and
terminal slot erased. Cold boot and OS Reset RAM both showed fallback E's
17-tile **EvoProbe** Home, with no persistent flash change. Evidence:
`.build/fallback-combined-v2-handoff-mmdd5q1j/summary.json`.

The E-present postflight at
`.build/fallback-combined-v2-full-w3ynnfrk/fallback-postflight-v2-w94ksuvy/`
passed Reset RAM, selected/idle icon, Apps-list, GC menu/completion, active
Archive hash, signed-image, journal relocation, and journal token checks.
It stopped on the next cold-Home assertion: **fallback E's 17-tile Home was
selected instead of C's 18-tile Home**. Both E and C remained active and GC
preserved their bytes. This is an emulator-observed GC regression, not a
completed GC-safe install. The selector cause and host-only variant controls
are documented in `FALLBACK_NO_RETIRE_VARIANT_CONTROL.md`.

All images here are disposable emulator copies. No physical calculator was
accessed, and the old passing no-E v2 trial remains unchanged.
