# Compact GD stage dispatch capacity

`tools/validate_compact_gd_dispatch_capacity.py` measures a smaller alternative
to the existing 660-byte Archive Python stage decoder. It reads the pinned
physical-order 4 KiB `GCFIXB` hook and source-built `GD00`, then builds a
**hypothetical** adjacent `EVGD` AppVar dispatcher. The AppVar would contain
the 640-byte native stage directly after the verified eight-byte AppVar
envelope, avoiding the Python bytes-literal decoder. The current package does
not contain or transfer this AppVar.

The source-built dispatcher is 204 bytes when it copies the checked stage to
RAM before calling it. A second candidate that calls the stage directly from
Archive is 188 bytes; that execution path has **not** run in the emulator.
Both candidates check a unique adjacent record's magic, active status, type,
length, name, envelope, and full stage FNV before calling code. They assume
the module is adjacent to the hook, which would need its own guarded transfer
order and a regenerated GD target manifest.

The current hook has 361 erased bytes in total, spread across separate gaps.
Its largest contiguous gap is 104 bytes, followed by 84 and 68 bytes. Neither
candidate fits one gap. At the mandatory `resume` entry, the existing bytes
are `55 21 8c 46`; Thumb forward branches into each of the three largest
gaps require 0-to-1 bit changes, which Archive flash programming cannot make.
The matching source-built callback resumes through OS address `0x00382715`
and branches to `0x00382537`; these are the verified Archive iterator path,
not a reusable stage decoder. Reusing its fixed icon and runner copy loops
would also require a new return path.

Run `python tools/validate_compact_gd_dispatch_capacity.py` to reproduce the
byte counts and branch checks. The latest evidence is in ignored
`.build/compact-gd-dispatch-nfk4n5bm/summary.json`. This only rules out the
measured direct AppVar candidates as a simple in-place patch at this callback
site. It does not rule out a new hook record, a different entry patch, or a
smaller design. No calculator, guest flash, or emulator source was changed.
