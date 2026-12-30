# Rebuilding the v7 source package

`python tools/validate_v7_reproducibility.py` rebuilds v6 and v7 source
artifacts into a fresh ignored `.build/v7-source-repro-*/` directory. It
compares both indexes and every indexed artifact hash with the existing
measured builds. It also confirms that a changed source flash is refused
before a build begins and that none of the seed files changed. The replay
does not open USB or install anything on a calculator.

The replay needs two original, user-supplied 16 MiB emulator flash fixtures:
the post-GarbageCollect 4 KiB `GCFIXB` source and the 12 KiB donor. Their
SHA-256 values are pinned in `tools/rebuild_resident_v6.py`. It also needs
two v6 guest-installed flash fixtures, the v6 ZIP, and the six v6 wrapper
files and manifest. Those are **intermediate seed artifacts for this fast
replay**; the v6 guest validation and materialization commands in
[V6_PACKAGE.md](V6_PACKAGE.md) describe how to produce them from the two
original flashes with the local OS bundle, compiler, and emulator. All
inputs remain under ignored `.build` and are never committed.

The 2026-12-30 replay produced identical 49-artifact v6 and 56-artifact v7
indexes: `8c52e9ca…a5418154d` and `aee30b4c…e19`. A changed source was
rejected, and all input hashes remained intact. Evidence is in ignored
`.build/v7-source-repro-f0cb_4do/summary.json`. The separate
`tools/validate_resident_v7_package.py` checks the local ZIP, extraction,
and altered-stage refusal.

This is not a build from a fresh checkout plus a stock OS bundle alone. The
repository does not reconstruct the two original Archive flash fixtures from
stock firmware and saved user variables. Their exact Archive layout and
payloads are needed to reproduce the pinned v7 bytes. A portable SDK release
needs either a safe generator for those fixtures or a layout-independent
builder that derives guarded stages from a fresh device preflight. The
current v7 package is tied to this measured layout and remains an emulator
candidate; rebuilding it does not validate a physical installation.
