# GD14 physical continuation result

On 2026-12-30, one guarded `GD14` stage completed on the TI-84 Evo running
OS `7.1.0.4421`, using the reviewed
[GD13 boundary](V7_GD13_PHYSICAL_RESULT.md) as its parent. Earlier writers
were not replayed.

| Check | Physical result |
| --- | --- |
| Passive USB preflight | Device identity and directory matched the saved GD13 baseline; no RAM Python program was listed. |
| Fresh prewrite probes | `GDNEXT 78`, then `GDBK14 42` |
| Guarded writer | `NATIVE 42` from packaged `GD14` |
| Fresh postflight | `GDNEXT 79` |
| Visible Archive files | Three exports of each of 13 variables matched the saved baselines byte for byte. |

The one-use boundary is
`.build/usb-control/v7-data-after-gd12-2026-12-30-a/GD14/boundary.json`
with SHA-256
`a5d3c08000d9f6de121eb123e76a09de32bfbb2f95419f39405fcd75c213a78c`.
The claim SHA-256 is
`74c386e9ad5a65ae3c4842cec45df098a414e5974468547b14f2b51aa0838346`.
The fixed entry lock, claim, and evidence marker remain in place; do not
repeat `GD14`. Screenshots, 39 exports, and ordered USB events are saved under
`.build/usb-control/v7-data-after-gd12-2026-12-30-a/GD14/evidence/`.

This verifies the measured physical stage result, next-stage status, and
visible Archive exports. The calculator's full flash was not dumped. A
separate disposable emulator trial showed only the GD14 target changing and
unchanged signed bytes. GD15 subsequently passed its own guarded physical
continuation; see [its result](V7_GD15_PHYSICAL_RESULT.md).
