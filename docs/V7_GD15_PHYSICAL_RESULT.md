# GD15 physical continuation result

On 2026-12-30, one guarded `GD15` stage completed on the TI-84 Evo running
OS `7.1.0.4421`, using the reviewed
[GD14 boundary](V7_GD14_PHYSICAL_RESULT.md) as its parent. Earlier writers
were not replayed.

| Check | Physical result |
| --- | --- |
| Passive USB preflight | Device identity and directory matched the saved GD14 baseline; no RAM Python program was listed. |
| Fresh prewrite probes | `GDNEXT 79`, then `GDBK15 42` |
| Guarded writer | `NATIVE 42` from packaged `GD15` |
| Fresh postflight | `GDNEXT 80` |
| Visible Archive files | Three exports of each of 13 variables matched the saved baselines byte for byte. |

The one-use boundary is
`.build/usb-control/v7-data-after-gd12-2026-12-30-a/GD15/boundary.json`
with SHA-256
`cd4268223f3f59ee26b818340c7aee547481f0ca474c8d56c7d71f7f26477785`.
The claim SHA-256 is
`ffbc5c77b2f3d72b2f3e2442d483b3811d4c8c4c5efd86a337278cdf26bfa74e`.
The fixed entry lock, claim, and evidence marker remain in place; do not
repeat `GD15`. Screenshots, 39 exports, and ordered USB events are saved under
`.build/usb-control/v7-data-after-gd12-2026-12-30-a/GD15/evidence/`.

This verifies the measured physical stage result, next-stage status, and
visible Archive exports. The calculator's full flash was not dumped. A
separate disposable emulator trial showed only the GD15 target changing and
unchanged signed bytes. GD16 subsequently passed its own guarded physical
continuation; see [its result](V7_GD16_PHYSICAL_RESULT.md).
