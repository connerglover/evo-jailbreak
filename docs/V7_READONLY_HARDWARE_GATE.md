# v7 read-only calculator gate

The v7 package uses the current 14-record post-GC layout. Its packaged
`GDNEXT.py` is **not** the older `deliver/GDNEXT.py`. SHA-256 values:

| Read-only program | SHA-256 | Python source bytes | Native payload bytes |
| --- | --- | ---: | ---: |
| `deliver/GCRES.py` | `eae66e42977b73047b1b0ddd847658a82c59e169d9044fb6d5281175804b6fca` | 4,296 | 676 |
| `.build/resident-distinct-postgc-candidate-v7/GDNEXT.py` | `ff9411e85be32e8c2d5734bcaa563d704c6cd9a1f3fad5342569a74be4b20126` | 5,580 | 1,068 |

`python tools/validate_resident_v7_readonly_gate.py` passed on disposable
emulator flash. It verified the v7 local package and ZIP, exact program hashes,
normal completion without a guest reset, and no change to Archive or signed
images after transfer and run. The independent `GCRES` assembly probe and the
package generated `GDNEXT` probe showed:

| Emulator layout | GDNEXT | GCRES result |
| --- | --- | --- |
| Current 14-record layout | `GDNEXT 64` | `GCHOOK 42 14 16521492 4096 0x3b3f6da3`; `GCSPACE 16517352 1`; `GCAPPS 16531896 16530316 16526176` |
| Occupied byte in first target block | `GDNEXT 64` | `GCSPACE 16517352 0` |
| Occupied byte in second target block | `GDNEXT 45` | `GCSPACE 16517352 0` |
| Retired old hook | `GDNEXT 45` | `GCHOOK 46 0 0 0 0x0` |

The `GCRES` lines were read from the pinned screenshots, including wrapped
digits. Evidence: ignored `.build/v7-readonly-gate-7auh3r6m/summary.json`.
The first-block control matters: `GDNEXT 64` alone does not prove that its
first 256 target bytes are erased. Both probes must agree before considering
any writer.

## Manual read-only check

1. Transfer **`deliver/GCRES.py`** with WebTILP into calculator RAM and run it
   in the Python app. Send the complete `GCHOOK`, `GCSPACE`, and `GCAPPS` lines,
   including wrapped digits. Stop on a different value, error, or RAM clear.
2. After the GCRES result is reviewed, delete only its temporary `GCRES` RAM
   variable with WebTILP. Transfer the packaged **v7** `GDNEXT.py` above, run
   it in Python, and
   send the exact `GDNEXT ...` line. Expected on the current layout:
   `GDNEXT 64`. Stop on a different value, error, or RAM clear.

These programs read Archive flash but use the existing MicroPython native
loader, which changes Python objects in RAM. A transfer or run can therefore
clear RAM even when the flash probe is read-only. The source file sizes do not
measure available physical RAM. Keep the probes separate, keep SmartPad closed
while USB is attached, and do not run an installer stage, Reset RAM, or
GarbageCollect during this gate. No v7 hardware writer or automated probe mode
has been enabled.
