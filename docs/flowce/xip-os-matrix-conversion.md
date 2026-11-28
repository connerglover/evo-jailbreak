---
title: Evo OS Matrix A conversion
sidebar_position: 49
---

# Evo OS Matrix A conversion

FlowEVO's File menu can import a private `EVM1` Matrix A carrier, but that
record is not an Evo OS matrix variable. This trial decodes the **observed
signed-integer subset** of a Matrix A resource returned by the Evo OS's USB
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

`00e5` opens the outer matrix and each row; `00d9` closes each row and the
matrix. The resource's `arraylen` counts those tokens but excludes two
trailing zero words. Integers from 1 to 65,535 and negative examples through
-32,767 were observed. The decimal `1.5` used another token form and is
deliberately rejected. These observations do not define all Evo numeric
encodings or all matrix dimensions. The OS's exported CBOR adds metadata and
dimensions around the token bytes; the Archive itself contains the token
payload, not that wrapper.

## Checked conversion and guest execution

The [converter](../../tools/convert_evo_matrix.py) accepts only archived OS
7.1.0.4421 Matrix A metadata, a structurally complete integer token stream,
and 1–99 row and column dimensions. It rejects an unknown token, altered
length or name, and the observed decimal case. The
[decoder check](../../demo/flowce/evidence/flowevo-evo-matrix-converter.json)
uses guest-returned `1..4`, all-zero, negative, and larger-integer resources.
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

![FlowEVO result from an Evo OS Matrix A resource](evidence/flowevo-evo-matrix-import.png)

## Reproduce

From the repository root with the Phase 3 ARM tools, Python `cbor2`, the
OS bundle, and the sibling emulator checkout:

```powershell
python demo/flowce/validate_os_matrix_a.py
python demo/flowce/probe_matrix_tokens.py one-first one-second one-third one-fourth negative decimal large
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
```

The `--evo-resource` replay requires the checked `1..4` sample so it can
compare exact native history and display pixels. The converter itself
accepts the other observed integer matrices. The local `.build/` files are
disposable; the CBOR fixtures, compact JSON results, and screenshot are kept
under `demo/flowce/evidence/` and this page.

This is a **host-side conversion** of a guest OS resource. FlowEVO still
does not look up an Evo OS Matrix A directly from its native callback, and
no physical calculator has run this path. A full 1:1 port needs the OS
matrix lookup contract, all supported numeric element types, writes back
to OS variables, other matrix names, and hardware verification. The
separate first-key RAM reset of the full image remains unresolved.
