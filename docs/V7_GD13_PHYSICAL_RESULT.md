# GD13 physical continuation result

On 2026-12-30, one guarded `GD13` stage completed on the TI-84 Evo running
OS `7.1.0.4421`. Its parent was the reviewed, one-use
[GD12 boundary](V7_GD12_PHYSICAL_RESULT.md). Neither GD11 nor GD12 was replayed.

| Check | Physical result |
| --- | --- |
| Passive USB preflight | Device identity and directory matched the saved GD12 baseline; no RAM Python program was listed. |
| Fresh prewrite probes | `GDNEXT 77`, then `GDBK13 42` |
| Guarded writer | `NATIVE 42` from packaged `GD13` |
| Fresh postflight | `GDNEXT 78` |
| Visible Archive files | Three exports of each of 13 variables matched the saved baselines byte for byte. |

The one-use boundary is
`.build/usb-control/v7-data-after-gd12-2026-12-30-a/GD13/boundary.json`
with SHA-256
`59173ac4f2808a02d4030e7a6234ecb5f3f058e142fb97dd263ed30890febb5a`.
The claim SHA-256 is
`222c90c100f9f1d22a4c9c706032ad854f192ffe243bd5cca715bcf62f4089c3`.
The fixed entry lock, claim, and evidence marker remain in place; do not
repeat `GD13`. Screenshots, 39 exports, and ordered USB events are saved under
`.build/usb-control/v7-data-after-gd12-2026-12-30-a/GD13/evidence/`.

This establishes the measured physical stage result, next-stage status, and
visible Archive exports. The calculator's full flash was not dumped. An
independent disposable emulator trial showed the expected target-only flash
change and unchanged signed bytes. GD14 subsequently passed its own guarded
physical continuation; see [its result](V7_GD14_PHYSICAL_RESULT.md).
