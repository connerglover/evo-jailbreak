# GD20 physical continuation result

On 2026-12-30, one guarded `GD20` stage completed on the TI-84 Evo running
OS `7.1.0.4421`. The reviewed [GD19 boundary](V7_GD19_PHYSICAL_RESULT.md)
was its parent. No earlier writer was replayed.

| Check | Physical result |
| --- | --- |
| Passive USB preflight | Device identity and directory matched the saved baseline; no RAM Python program was listed. |
| Fresh prewrite probes | `GDNEXT 84`, then `GDBLOCK 42` from `GDBK20`. |
| Guarded writer | `NATIVE 42` from packaged `GD20`. |
| Fresh postflight | `GDNEXT 85`. |
| Visible Archive files | Three exports of each of 13 variables matched the saved physical baselines byte for byte. |

The one-use boundary is
`.build/usb-control/v7-data-after-gd12-2026-12-30-a/GD20/boundary.json`
with SHA-256
`077118c8cbbc1c948cdc15f4bb594d3632c88f5d6426e0f277375bc6dbbd7fb7`.
The claim SHA-256 is
`87a80ce1c346aa8039cd14532e1841142d00c6ad3f330031f44c35e6aa28d518`;
the marker SHA-256 is
`6d94f740b22c3a7ffed95fe41d1568c8845a5c5fe569ae775a6518a988c0faf7`.
The fixed entry lock, claim, and marker remain in place. Do not repeat
`GD20`. Its screenshots, ordered USB events, and 39 exports are saved in the
stage `evidence/` directory. The separate passive preflight is under
`.build/usb-control/v7-gd20-passive-preflight-2026-12-30-a/`.

Independent read-only review checked the parent pin, one-use records,
screenshot hashes and displayed results, event order, and every export.
This verifies the observed stage result and visible Archive data. It does
not provide a full calculator flash dump or establish later GarbageCollect
or Reset RAM behavior. GD21 requires its own reviewed gate and fresh preflight.
