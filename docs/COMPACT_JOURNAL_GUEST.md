# EVJOUR Archive acceptance: emulator checkpoint

`tools/validate_combined_journal_archive_guest.py` tested one compact
checkpoint record on a disposable stock OS 7.1.0.4421 emulator flash. The
guest ran a native Archive writer. No physical calculator or sibling emulator
source tree was changed.

The host model's raw 1,024-byte type-17 payload cold-booted, but the OS USB
directory did **not** list it. An OS Python-record envelope made the same
1,024-byte journal visible. The wrapped record is 1,064 data bytes plus a
44-byte Archive header. Five `#` bytes align the inner journal on a four-byte
boundary; its immutable prefix and mutable slots remain at fixed offsets.
The Python source body contains binary bytes and is storage only. Opening
`EVJOUR` as a Python program has not been tested and is not supported.

The successful guest run at `.build/journal-archive-guest-cuvjz422/summary.json`
observed:

| Check | Result |
| --- | --- |
| Native guest writer | Exact 1,064-byte data and 44-byte header; no other Archive or signed-image bytes changed |
| Cold boot and OS directory | Home returned; one archived `EVJOUR` appeared after cold boot |
| Reset RAM | Normal `RAM Cleared` flow; Archive and signed images unchanged |
| GarbageCollect | Retired `FILLER` removed; `EVJOUR` moved from `0xffff60` to `0xffffd4` with its data and header byte-identical |
| Post-GC cold boot | Home returned and OS directory still listed `EVJOUR` |

The inner journal SHA-256 was
`92c9e6714a862d362e002a5c8eaf7ba66867da74ac964f767b44d1cc44b724c7`.
The guest writer SHA-256 was
`edfac45e3507da46f9b11f3deca6cefe74b483945166dc411dcc928e2de3f170`.
The full run can be repeated with
`python tools/validate_combined_journal_archive_guest.py` when the ignored,
SHA-pinned combined-hook fixtures and authorized OS bundle are present.

This establishes an OS-accepted single-record **storage format** only. The
manifest used to populate it still describes the pre-journal hook addresses.
An actual installer must reserve the journal first, remeasure the resulting
Archive layout, rebuild and bind its hook stages, verify every executable
before running it, write progress slots through guarded guest code, and rescan
after GC or reset. No stage writer, self-resuming controller, or physical
EVJOUR installation was validated here.
