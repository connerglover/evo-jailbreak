# Resident continuation after Reset RAM

`python tools/validate_resident_reset_autoresume.py` tests the existing
GCFIXD resident runner in a disposable OS 7.1.0.4421 emulator fixture. It
transfers the archived `EVSA`–`EVSD` modules and `EVCKPA` checkpoint through
guest USB, checks their stored records, then starts the calculator's own
**Reset RAM** menu from the saved transfer state. It does not open Python or
run `DYRUN` after the reset.

Before Reset RAM, the Archive contains active GCFIXD and EVCKPA, with no
GCFIXC. The menu causes one guest system reset. On the first Home screen,
the resident callback reports marker `0x55`, selects checkpoint tag
`0x02002e0f`, activates GCFIXC, and retires GCFIXD. The final Archive and
signed-image region is byte-identical to an independent cold-boot installation
control. Home returns normally. Evidence:
`.build/resident-reset-auto-t6_nfd61/summary.json`.

This proves automatic continuation for this **preinstalled 12 KiB GCFIXD
resident runner and grouped-module package**. It does not make the newer
single-launcher `DYRUN` path automatically resume after an interrupted reset.
The GCFIXD installation, source Archive layout, and wrapper package are
fixture-pinned; none of these reset-continuation results has been tested on
the physical calculator.

## Guarded Python request prototype

`python tools/probe_resident_guarded_reset.py` starts earlier: GCFIXD and
`EVSA`–`EVSD` are active, but EVCKPA has not yet been transferred. A small
Python-launched native payload checks the pinned OS words, exact active
GCFIXD and module records, absence of GCFIXC, and an erased GCFIXC target.
It appends the 124-byte EVCKPA data and 44-byte header in data, tail, magic
order, then invokes the OS's deferred Reset RAM request. This sequencing
matters because transferring a separate reset script *after* EVCKPA makes
the resident runner complete GCFIXC during the USB transfer itself.

The disposable emulator request showed one system reset and the `RAM Cleared`
screen. Enter returned to Home; the resident callback activated GCFIXC and
retired GCFIXD. The resulting Archive and signed images matched the
independent cold-boot control byte for byte. A no-reset writer control
appended only EVCKPA. Retiring EVSD or changing one EVSB data byte caused
`NATIVE 45`, with no reset or Archive change. Forced stops after EVCKPA data
and header tail printed `NATIVE 50` and `NATIVE 51`; a fresh run resumed the
partial record, requested one reset, and converged to the same Archive.
Evidence: `.build/resident-guarded-reset-wk_2f8d6/summary.json`.

This is a fixture-pinned research payload. Its FNV fingerprints and internal
OS addresses are not a hardware safety claim, and the current physical
calculator does not have this 12 KiB GCFIXD runner installed. The newer
`DYRUN` path remains a separate installer design.
