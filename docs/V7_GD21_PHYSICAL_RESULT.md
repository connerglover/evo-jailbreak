# GD21 physical continuation result

On 2026-12-30, one guarded `GD21` stage completed on the TI-84 Evo running
OS `7.1.0.4421`. The reviewed [GD20 boundary](V7_GD20_PHYSICAL_RESULT.md)
was its parent. No earlier writer was replayed.

| Check | Physical result |
| --- | --- |
| Passive USB preflight | Device identity and directory matched the saved baseline; no RAM Python program was listed. |
| Fresh prewrite probes | `GDNEXT 85`, then `GDBLOCK 42` from `GDBK21`. |
| Guarded writer | `NATIVE 42` from packaged `GD21`. |
| Fresh postflight | `GDNEXT 86`. |
| Visible Archive files | Three exports of each of 13 variables matched the saved physical baselines byte for byte. |

The one-use boundary is
`.build/usb-control/v7-data-after-gd12-2026-12-30-a/GD21/boundary.json`
with SHA-256
`d6b3f683c51749fb77971de57488db3e901be785ef447c82a998fcf463fc5e85`.
The claim SHA-256 is
`bb35203630f2fd5d135a754967ef884c7ae7d6b3ac3ce2ada5e7ebe0cdb32c18`;
the marker SHA-256 is
`c36c009fb93b5ba36083b93c725a264773f6351bca3d443b9220e28121088129`.
The fixed entry lock, claim, and marker remain in place. Do not repeat
`GD21`. Its screenshots, ordered USB events, and 39 exports are saved in the
stage `evidence/` directory. The separate passive preflight is under
`.build/usb-control/v7-gd21-passive-preflight-2026-12-30-a/`.

Independent read-only review checked the parent pin, one-use records,
screenshot hashes and displayed results, event order, and every export.
This verifies the observed stage result and visible Archive data. It does
not provide a full calculator flash dump or establish later GarbageCollect
or Reset RAM behavior. GD22 requires its own reviewed gate and fresh preflight.

A separate [read-only postwrite probe](GD21_POSTREADBACK_PHYSICAL_RESULT.md)
later returned `GDNEXT 86` and `GDBLOCK 44` with matching Archive exports.
