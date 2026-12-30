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
