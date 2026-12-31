# GD17 physical continuation result

On 2026-12-30, one guarded `GD17` stage completed on the TI-84 Evo running
OS `7.1.0.4421`, using the reviewed
[GD16 boundary](V7_GD16_PHYSICAL_RESULT.md) as its parent. Earlier writers
were not replayed.

| Check | Physical result |
| --- | --- |
| Passive USB preflight | Device identity and directory matched the saved GD16 baseline; no RAM Python program was listed. |
| Fresh prewrite probes | `GDNEXT 81`, then `GDBK17 42` |
| Guarded writer | `NATIVE 42` from packaged `GD17` |
| Fresh postflight | `GDNEXT 82` |
| Visible Archive files | Three exports of each of 13 variables matched the saved baselines byte for byte. |

The one-use boundary is
`.build/usb-control/v7-data-after-gd12-2026-12-30-a/GD17/boundary.json`
with SHA-256
`5af47b8860b2613e9386404ccc94710044570750699c1c52a8c8ac3861916570`.
The claim SHA-256 is
`f6b6a11f8e4d1dc0a05bd45564452b5312f408f89f4e2f5de7cb297cd7288982`.
The fixed entry lock, claim, and evidence marker remain in place; do not
repeat `GD17`. Screenshots, 39 exports, and ordered USB events are saved under
`.build/usb-control/v7-data-after-gd12-2026-12-30-a/GD17/evidence/`.

This verifies the measured physical stage result, next-stage status, and
visible Archive exports. The calculator's full flash was not dumped. A
separate disposable emulator trial showed only the GD17 target changing and
unchanged signed bytes. GD18 remains unrun and needs its own reviewed parent
pin, fresh probes, and one-use physical entry.
