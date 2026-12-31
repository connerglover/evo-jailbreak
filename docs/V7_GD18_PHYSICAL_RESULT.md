# GD18 physical continuation result

On 2026-12-30, one guarded `GD18` stage completed on the TI-84 Evo running
OS `7.1.0.4421`. The reviewed [GD17 boundary](V7_GD17_PHYSICAL_RESULT.md)
was its parent. No earlier writer was replayed.

| Check | Physical result |
| --- | --- |
| Passive USB preflight | Device identity and visible Archive directory matched the saved baseline; no RAM Python program was listed. |
| Fresh prewrite probes | `GDNEXT 82`, then `GDBLOCK 42` from `GDBK18`. |
| Guarded writer | `NATIVE 42` from packaged `GD18`. |
| Fresh postflight | `GDNEXT 83`. |
| Visible Archive files | Three exports of each of 13 variables matched the saved physical baselines byte for byte. |

The one-use boundary is
`.build/usb-control/v7-data-after-gd12-2026-12-30-a/GD18/boundary.json`
with SHA-256
`9d15eab31f4cbaf48ea7bf14a3a6b986cb96bc5e84bcc49508aac2f6b63d211b`.
The claim SHA-256 is
`d7add0af3296be38ef66970d917f945869a3ecffd40319a7909f4d9e128c4047`;
the marker SHA-256 is
`fe568c2057178fc0d7849f9b832be8a3aa3a7c13029fd99b94a419a8e3996f43`.
The fixed entry lock, claim, and evidence marker remain in place. Do not
repeat `GD18`. The four result screenshots, ordered USB events, and 39 exports
are saved in its `evidence/` directory. The separate passive preflight is
saved under `.build/usb-control/v7-gd18-passive-preflight-2026-12-30-b/`.

Independent read-only review checked the parent pin, one-use records,
screenshot hashes and displayed results, event order, and all exports. This
verifies the observed stage result and visible Archive data. It does not
provide a full calculator flash dump or establish later GarbageCollect or
Reset RAM behavior. GD19 requires its own reviewed gate and fresh preflight.
