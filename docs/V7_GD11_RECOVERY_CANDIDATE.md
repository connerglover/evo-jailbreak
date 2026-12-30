# GD11 recovery candidate

## Current calculator evidence

The original GD11 writer stopped during USB transfer and retains its
`block_writer_ambiguous` journal and one-use intent. It has not been retried.
Later read-only hardware checks returned `GDBLOCK 42` (all 256 target bytes
erased) and `GDNEXT 75`. All 13 visible Archive exports matched their saved
byte hashes, and the temporary probe programs were removed from RAM. See
[the evidence record](V7_GD11_AMBIGUOUS_RECOVERY.md).

## Distinct writer

`tools/build_gd11_recovery_writer.py` derives `GDR11.py` from the pinned v7
GD11 source. It adds an exact 64-word erased-target guard after the original
layout checks and before the FlashWrite call. The original postwrite comparison
is retained. The generated v2
program SHA-256 is
`21adc391e0275b271200a0c3a12d444c8f2ea04eefd76dce720a9f15a0a59c78`.
The original GD11 program SHA-256 is
`4880db21a8f53a1e42061ae0651be7af285348331dfa3b60131881289ddd329e`.
They are separate programs; the original writer remains blocked.

`tools/validate_gd11_recovery_writer.py` tested v2 in disposable emulator
flash. Evidence is `.build/v7-GD11-recovery-writer-5_7defqk/summary.json`.

| Target fixture | Result | Persistent flash |
| --- | --- | --- |
| Erased | `NATIVE 42` | Exactly the GD11 block written |
| Occupied | `NATIVE 45` | Unchanged |
| Synthetic 64-byte partial | `NATIVE 45` | Unchanged |
| Already complete | `NATIVE 45` | Unchanged |
| Earlier prefix tampered | `NATIVE 46` | Unchanged |

Signed-image bytes stayed unchanged in these emulator controls. The partial
fixture is not a live power-loss test. None of these tests used COM4.

## Physical gate

No recovery writer has been sent to hardware. A physical controller must
bind one durable recovery intent to this device and the original ambiguous
evidence, verify fresh `GDNEXT 75` and independent `GDBK11 42` screenshots,
check all 13 exports, recheck identity and probe age after the exports, and
permit exactly one `GDR11` write. Any transfer or run ambiguity must stop it
without replay. Postflight needs `GDNEXT 76`, matching exports, and a reviewable
result screen before GD12 can begin. The offline fake controller draft is not
a physical installation path.
