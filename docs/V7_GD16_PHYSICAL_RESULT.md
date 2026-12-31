# GD16 physical continuation result

On 2026-12-30, one guarded `GD16` stage completed on the TI-84 Evo running
OS `7.1.0.4421`, using the reviewed
[GD15 boundary](V7_GD15_PHYSICAL_RESULT.md) as its parent. Earlier writers
were not replayed.

| Check | Physical result |
| --- | --- |
| Passive USB preflight | Device identity and directory matched the saved GD15 baseline; no RAM Python program was listed. |
| Fresh prewrite probes | `GDNEXT 80`, then `GDBK16 42` |
| Guarded writer | `NATIVE 42` from packaged `GD16` |
| Fresh postflight | `GDNEXT 81` |
| Visible Archive files | Three exports of each of 13 variables matched the saved baselines byte for byte. |

The one-use boundary is
`.build/usb-control/v7-data-after-gd12-2026-12-30-a/GD16/boundary.json`
with SHA-256
`fd44dabe18895cfa9f013b8e4a02a656434a5551156d4db60530c3cec3d1a8e7`.
The claim SHA-256 is
`58bc418e6352ee72695b9f1738a3fc15445950dd2f66f5e6b66501fbf3403a4e`.
The fixed entry lock, claim, and evidence marker remain in place; do not
repeat `GD16`. Screenshots, 39 exports, and ordered USB events are saved under
`.build/usb-control/v7-data-after-gd12-2026-12-30-a/GD16/evidence/`.

This verifies the measured physical stage result, next-stage status, and
visible Archive exports. The calculator's full flash was not dumped. A
separate disposable emulator trial showed only the GD16 target changing and
unchanged signed bytes. GD17 subsequently passed its own guarded physical
continuation; see [its result](V7_GD17_PHYSICAL_RESULT.md).
