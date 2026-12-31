# GD12 physical continuation result

On 2026-12-30, one guarded `GD12` stage completed on the TI-84 Evo running
OS `7.1.0.4421`. Its parent was the distinct, one-use
[GD11 recovery boundary](V7_GD11_PHYSICAL_RESULT.md). The GD11 writer was not
replayed.

| Check | Physical result |
| --- | --- |
| Passive USB preflight | Device identity and file directory matched the saved GD11 baseline; no RAM Python program was listed. |
| Fresh prewrite probes | `GDNEXT 76`, then `GDBK12 42` |
| Guarded writer | `NATIVE 42` from packaged `GD12` |
| Fresh postflight | `GDNEXT 77` |
| Visible Archive files | Three exports of each of 13 variables matched the saved baselines byte for byte. |

The separate GD12 one-use boundary is
`.build/usb-control/v7-hardware-probe-2026-12-29-a/GD12-after-GDR11-boundary.json`
with SHA-256
`55f3d4a94f7dcae6860443856be7d5e40f5f809afd9dbf7e689674a04782be39`.
The claim SHA-256 is
`c5dd39b58a590b2f5bca56412a5b70b3b9f5cb64c887b132ad2ac3612f22e4fc`.
Screenshots, 39 exports, and the ordered USB events are saved under
`.build/usb-control/v7-gd12-after-gdr11-2026-12-30-a/`. Keep the claim and
evidence marker; do not repeat `GD12`.

This verifies the measured physical stage result, next-stage status, and
visible Archive exports. The calculator's full flash was not dumped; exact
target-only flash changes and unchanged signed bytes were checked in a
separate disposable emulator trial. GD13 subsequently passed its own guarded
physical continuation; see [its result](V7_GD13_PHYSICAL_RESULT.md).
