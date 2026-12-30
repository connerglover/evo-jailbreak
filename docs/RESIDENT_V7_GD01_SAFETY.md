# GD01 continuation safety gate

The narrowly scoped physical GD01 path is enabled for separate supervised
phases. General installation and stages after GD01 remain disabled. No GD01
writer has run on the calculator.

`python tools/build_resident_v7_gd01_safety.py` builds `GD1SAFE.py` under
`.build/v7-gd01-safety/`. Its 736-byte native probe reads the first two
256-byte GCFIXD staging blocks on OS 7.1.0.4421. It independently checks the
complete GD00 block fingerprint and whether GD01 is erased, compatible with
an interrupted write, complete, or incompatible. It writes no Archive flash.

| `GD1SAFE` result | Meaning | GD01 writer gate |
| --- | --- | --- |
| 42 | GD00 complete; GD01 erased | Eligible |
| 43 | GD01 compatible partial data | Refused |
| 44 | GD01 complete | Refused |
| 45 | GD00 differs | Refused |
| 46 | GD01 has incompatible zero bits | Refused |
| 47 | Pinned OS words differ | Refused |

The controller now requires `preflight` (`GDNEXT 65`), manual RAM program
cleanup, `safety` (`GD1SAFE 42`), another manual cleanup, then `write`. The
write phase rechecks both screenshots and their hashes, OCR results, session
identity, visible Archive backups, and the five-minute time window before it
creates a writer-intent file beside the GD00 parent journal. The intent file
is created exclusively and its contents are fsynced **before** the GD01 writer
call. The containing directory is not fsynced, so durability across sudden
host power loss is not proven. Recreating only the stage-one journal cannot
erase that parent marker or replay an ambiguous writer. An intent file is
never removed automatically.

`python tools/validate_resident_v7_gd01_safety.py` exercised the block states
and an OS-word mismatch control in disposable emulator flash. That control
compiles a test-only probe expecting the wrong OS word; it leaves the signed
firmware intact so the guest can boot. Each probe left Archive and signed
images byte-identical. Evidence:
`.build/v7-gd01-safety-ezu8m1zs/summary.json`. Directly changing the signed
OS word in the source flash prevented USB transfer (`Remote("BZ")`), so that
variant did not exercise the probe.

`python tools/validate_resident_v7_stage1_usb.py` then exercised the concrete
guest USB and Python-screen path, observed `GDNEXT 65`, `GD1SAFE 42`, GD01
`NATIVE 42`, and `GDNEXT 66`, and checked the exact 256-byte GD01 write.
The occupied-target guest refused at the safety screen with no writer call.
Fake controls confirmed that an ambiguous writer remains blocked after
deleting and recreating `v7-stage1.jsonl`; its parent intent file remains.
Evidence: `.build/v7-stage1-guest-18a8d6dq/summary.json`.

These tests did not open COM4 or run GD01 on the physical calculator. The
read-only probe is outside the pinned v7 ZIP and has its own pinned SHA-256
check before transfer.
