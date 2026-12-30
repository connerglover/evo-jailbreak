# GD11 physical recovery result

On 2026-12-30, the distinct one-use `GDR11` recovery completed on the
TI-84 Evo running OS `7.1.0.4421`. The original ambiguous `GD11` writer was
not replayed.

| Check | Physical result |
| --- | --- |
| Passive USB preflight | Device identity and full file list matched the saved post-cleanup copies; Home grid appeared in a screenshot; no RAM Python program was listed. |
| Fresh prewrite probes | `GDNEXT 75`, then `GDBK11 42` |
| Distinct writer | `NATIVE 42` from `GDR11` |
| Fresh postflight | `GDNEXT 76` |
| Visible Archive files | All 13 exported variables matched the saved backup before the probes, before the writer, and after postflight. |

The one-use boundary is
`.build/usb-control/v7-hardware-probe-2026-12-29-a/GD11-recovery-boundary.json`
with SHA-256
`e0ef4767950a478ae39cbf122d74fda3d60a40d177f45ba37228067677999625`.
Screenshots, 39 exports, and paired USB events are in
`.build/usb-control/v7-gd11-distinct-recovery-2026-12-30-a/`.
The original ambiguous journal and intent retained their pinned hashes.
The reviewed one-use claim and independent marker remain present; do not run
`GDR11` again.

An independent read-only audit checked the four ordered transfer/run/result
triplets, all 39 export hashes, the original evidence, and the distinct
boundary. `python tools/validate_gd12_recovery_parent.py` accepted the
boundary as a GD12 parent. This proves the measured physical GD11 stage and
visible Archive exports, not a direct full-flash comparison or later GD12
installation. The signed-image and exact-flash-delta controls remain
emulator evidence.

GD12 needs its own guarded physical controller, fresh probes and backups,
one-use intent, and postflight. The existing GD12 candidate is offline only.
