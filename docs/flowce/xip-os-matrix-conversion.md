---
title: Evo OS matrix conversion
sidebar_position: 49
---

# Evo OS matrix conversion

FlowEVO's File menu can import a private `EVM1` Matrix A carrier, but that
record is not an Evo OS matrix variable. This trial decodes the **observed
integer and packed-decimal forms** of matrix resources returned by the Evo OS's USB
service, packs it as `EVM1`, then imports and evaluates it through the
original FlowCE menu in the OS 7.1.0.4421 emulator.

The [guest transfer probe](../../demo/flowce/probe_matrix_tokens.py) sent
independent 2×2 CSV matrices to fresh guest boots and fetched Matrix A from
the OS. Its [token record](../../demo/flowce/evidence/flowevo-os-matrix-tokens.json)
and retained CBOR resources include four single-one probes that establish
cell order. The OS's native
16-bit token array stores rows from bottom to top and cells within each row
from right to left. The checked integer cases found:

| Value | Observed 16-bit words for one cell |
| --- | --- |
| Zero | `0000 001f` |
| Positive `n` | `n 0001 001f` |
| Negative `-n` | `n 0001 0020` |
| Decimal | Four little-endian BCD words, exponent/sign word, `0023` |

`00e5` opens the outer matrix and each row; `00d9` closes each row and the
matrix. The resource's `arraylen` counts those 16-bit tokens. A later
[shape probe](../../demo/flowce/evidence/flowevo-os-matrix-shapes.json)
found that `data` may end with a variable number of zero bytes after them:
one for 1×1, four for the original 2×2 case, six for 2×3, three for 3×1,
and sixteen for 4×4. A fresh 10×10 transfer had one hundred zero tail bytes.
In every checked shape the tail length equals `rows × columns`. Thus `size`
need not be even, and the converter validates that exact cell-count tail
instead of assuming two zero words. Integers from
1 to 65,535 and negative examples through -32,767 were observed. The decimal
probes show 16 packed decimal digits in
four words, most significant digit first after reversing the word order.
The next word's high byte is a signed base-10 exponent; its low byte is
`01` for positive or `ff` for negative. For example, `1.5` has digits
`1500000000000000`, exponent zero, and a positive sign. `0.5` has digits
`5000000000000000` and exponent -1. The decimal token ends with `0023`.
Independent samples covered both signs, exponents -8 through 2, and a
16-digit input. The OS returned that last input, `1.234567890123456`, with
trailing zero BCD digits after `1.2345678901234`; the converter cannot
recover precision that the transfer already discarded. These observations do not define all Evo numeric
encodings or all matrix dimensions. The OS's exported CBOR adds metadata and
dimensions around the token bytes; the Archive itself contains the token
payload, not that wrapper.

A separate [name probe](../../demo/flowce/evidence/flowevo-os-matrix-names.json)
sent the same `1..4` matrix under every OS name A through J on fresh guest
boots. The returned name tokens run from `20 e8 00 00` for A to
`29 e8 00 00` for J, with identical value tokens. The converter uses the
returned token to choose `MATA` through `MATJ`; it does not use the source
filename as a name.

## Checked conversion and guest execution

The [converter](../../tools/convert_evo_matrix.py) accepts only archived OS
7.1.0.4421 matrix A–J metadata, a structurally complete observed integer or
packed-decimal token stream, and 1–99 row and column dimensions. It rejects
an unknown token, altered length or name, invalid BCD digits, and an invalid
sign byte. The
[decoder check](../../demo/flowce/evidence/flowevo-evo-matrix-converter.json)
uses guest-returned zero, signed integer, and decimal resources.
The resulting `1..4` carrier has SHA-256
`d68f7c6ac800f502fbb3fec376659792a0fdb340db2de09f7fcf5c2a86b0dad3`.

The [end-to-end guest replay](../../demo/flowce/evidence/flowevo-evo-matrix-import.json)
sent that carrier by guest USB and selected File → Import Matrix A through
the original `get_timatrix()` adapter and native Giac. The editor held
`[[1,2],[3,4]]=>a`; the result was the same 2×2 matrix. After a fresh
emulator boot, the File menu reimported the same Archive record. Eleven
guest stages reported zero resets, and the XIP executable bytes were
unchanged. The earlier CSV carrier path also passed its full replay after
the validator was extended.

The [decimal replay](../../demo/flowce/evidence/flowevo-evo-matrix-decimal-import.json)
used the guest-returned `1.5` resource. FlowEVO's native Giac displayed it
as `3/2`, preserved the matrix through a fresh emulator boot, and reported
zero resets in 11 guest stages. Its converted carrier has SHA-256
`eaf3f38436fef2b05482cc80fd012f07642ab2f4e146b74823eb8cd346f85362`.

The [Matrix B replay](../../demo/flowce/evidence/flowevo-evo-matrix-b-import.json)
sent a separate OS Matrix B resource, selected B at the original File menu
prompt, evaluated `[[1,2],[3,4]]=>b`, and reimported it after a fresh
emulator boot. Its carrier has SHA-256
`2d173ab16f1aa6bfba5873ede72d93a6ec8ac3240ba5f40f0852c5c644b30460`.
The pinned FlowCE menu accepts A–I; the name probe and host converter cover
J, but the standard menu has no J route.

![FlowEVO result from an Evo OS Matrix A resource](evidence/flowevo-evo-matrix-import.png)

![FlowEVO fractional matrix result from an Evo decimal resource](evidence/flowevo-evo-matrix-decimal-import.png)

![FlowEVO result from an Evo OS Matrix B resource](evidence/flowevo-evo-matrix-b-import.png)

## Reproduce

From the repository root with the Phase 3 ARM tools, Python `cbor2`, the
OS bundle, and the sibling emulator checkout:

```powershell
python demo/flowce/validate_os_matrix_a.py
python demo/flowce/probe_matrix_tokens.py
python demo/flowce/probe_matrix_names.py
python demo/flowce/validate_evo_matrix_converter.py
python tools/convert_evo_matrix.py `
  demo/flowce/evidence/flowevo-os-matrix-a-one-four.cbor `
  --output .build/flowce/converted-matrix-a.8mp2
```

Build a direct, OS-owned FlowEVO XIP image with the flags in the
[idle menu trial](xip-menu-warm-trial.md#reproduce), use its printed run
directory as `$run`, then replay the actual menu import:

```powershell
python demo/flowce/validate_xip_matrix_import.py $run `
  --evo-resource demo/flowce/evidence/flowevo-os-matrix-a-one-four.cbor
python demo/flowce/validate_xip_matrix_import.py $run `
  --evo-resource demo/flowce/evidence/flowevo-os-matrix-a-decimal.cbor
python demo/flowce/validate_xip_matrix_import.py $run `
  --evo-resource demo/flowce/evidence/flowevo-os-matrix-B.cbor
```

The `--evo-resource` replay accepts the checked A `1..4`, A `1.5`, and B `1..4` samples so
it can compare exact native history and display pixels. The converter itself
accepts the other observed integer and packed-decimal matrices. The local `.build/` files are
disposable; the CBOR fixtures, compact JSON results, and screenshot are kept
under `demo/flowce/evidence/` and this page.

This page describes a **host-side conversion** of a guest OS resource. The
later [direct OS matrix trial](xip-native-os-matrix-trial.md) reads the
observed archived records in FlowEVO's native callback in the emulator.
No physical calculator has run either matrix path. A full 1:1 port needs
the OS matrix lookup contract or a complete Archive parser, remaining
numeric element types, precision behavior, writes back to OS variables,
UI routes for C–J, and hardware verification. The
separate first-key RAM reset of the full image remains unresolved.
