# GD19 physical continuation result

On 2026-12-30, one guarded `GD19` stage completed on the TI-84 Evo running
OS `7.1.0.4421`. The reviewed [GD18 boundary](V7_GD18_PHYSICAL_RESULT.md)
was its parent. No earlier writer was replayed.

| Check | Physical result |
| --- | --- |
| Passive USB preflight | Device identity and directory matched the saved baseline; no RAM Python program was listed. |
| Fresh prewrite probes | `GDNEXT 83`, then `GDBLOCK 42` from `GDBK19`. |
| Guarded writer | `NATIVE 42` from packaged `GD19`. |
| Fresh postflight | `GDNEXT 84`. |
| Visible Archive files | Three exports of each of 13 variables matched the saved physical baselines byte for byte. |

The one-use boundary is
`.build/usb-control/v7-data-after-gd12-2026-12-30-a/GD19/boundary.json`
with SHA-256
`362d364ca6604894b93abd94a476229db555fc11199ad04146e74ebcbf4a342a`.
The claim SHA-256 is
`f115ee065fedc525a28b7a2e98f21dbd4c6ec85c94f257784ab2bbc34afad81a`;
the marker SHA-256 is
`2ea38b664e33298ab44663a86f5c3dcc9deb8974c72e21a06ea9471996fb40fd`.
The fixed entry lock, claim, and marker remain in place. Do not repeat
`GD19`. Its screenshots, ordered USB events, and 39 exports are saved in the
stage `evidence/` directory. The separate passive preflight is under
`.build/usb-control/v7-gd19-passive-preflight-2026-12-30-a/`.

Independent read-only review checked the parent pin, one-use records,
screenshot hashes and displayed results, event order, and every export.
This verifies the observed stage result and visible Archive data. It does
not provide a full calculator flash dump or establish later GarbageCollect
or Reset RAM behavior. GD20 requires its own reviewed gate and fresh preflight.
