# GD22 physical continuation result

On 2026-12-30, one guarded `GD22` stage completed on the TI-84 Evo running
OS `7.1.0.4421`. The reviewed [GD21 boundary](V7_GD21_PHYSICAL_RESULT.md)
was its parent. No earlier writer was replayed.

| Check | Physical result |
| --- | --- |
| Passive USB preflight | Device identity and directory matched the saved baseline; no RAM Python program was listed. |
| Fresh prewrite probes | `GDNEXT 86`, then `GDBLOCK 42` from `GDBK22`. |
| Guarded writer | `NATIVE 42` from packaged `GD22`. |
| Fresh postflight | `GDNEXT 87`. |
| Visible Archive files | Three exports of each of 13 variables matched the saved physical baselines byte for byte. |

The one-use boundary is
`.build/usb-control/v7-data-after-gd12-2026-12-30-a/GD22/boundary.json`
with SHA-256
`9229d5452033e0a469761177b98800d11fa9ecfc6db9145f49485ab9ec172ee6`.
The claim SHA-256 is
`4ce101007845cd8f89913527bc1d494187016e24ce105dd929ce490b5e48488a`;
the marker SHA-256 is
`ce963e42e5e1fe7a41f09c9c2465a54920ab98f387819691bc1fc2938c05fc73`.
The fixed entry lock, claim, and marker remain in place. Do not repeat
`GD22`. Its screenshots, ordered USB events, and 39 exports are saved in the
stage `evidence/` directory. The separate passive preflight is under
`.build/usb-control/v7-gd22-passive-preflight-2026-12-30-a/`.

Independent read-only review checked the parent pin, one-use records,
screenshot hashes and displayed results, event order, and every export.
This verifies the observed stage result and visible Archive data. It does
not provide a full calculator flash dump or establish later GarbageCollect
or Reset RAM behavior. GD23 requires its own reviewed gate and fresh preflight.
