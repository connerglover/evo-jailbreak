---
title: Evo matrix variables
sidebar_position: 4
---

# Evo matrix variables

FlowCE's `get_timatrix()` asks the CE OS for dimensions and each numeric
element of matrices A–J. The FlowEVO ARM adapter can import a private
`EVM1` Archive matrix record through the original FlowCE File menu. The
[direct OS matrix trial](../flowce/xip-native-os-matrix-trial.md) now reads
the **observed archived Evo matrix format** in the emulator, so the File
menu can import an OS variable without first converting it on the computer.
This is a read-only, OS 7.1.0.4421-specific Archive parser. A firmware
matrix API and physical calculator behavior remain unverified.

The separate [CE `.8xm` host converter](../flowce/xip-matrix-archive-trial.md#record-and-packer)
can populate that private `EVM1` record from an ordinary real matrix file.
A later [Evo Matrix A trial](../flowce/xip-os-matrix-conversion.md) decodes
observed integer and packed-decimal forms of the OS's native token payload
from its USB CBOR response. Separate guest transfers established the name
tokens for A–J. The converted A and B carriers were imported through
FlowEVO's guest File menu. That host converter remains an alternative route;
the pinned FlowCE menu exposes A–I, not J.
The [shape samples](../flowce/xip-native-os-matrix-trial.md) show that OS
matrix `data` has one zero tail byte **per cell** after its counted 16-bit
tokens in all checked 1×1 through 10×10 shapes. A reader must use `arraylen`
for the token boundary and validate the remaining bytes; assuming two
trailing zero words fails even for 1×1 and 3×1 matrices.

## OS 7.1.0.4421 guest evidence

The [Matrix A probe](../../src/bin/probe_matrix_a.rs) sends two numeric CSV
controls to fresh calculator guest boots using the same variable resource
that TI Connect Evo uses. The host encodes a CSV import request of type 60;
the supplied OS returns a typed Matrix A variable of type 6. The returned
CBOR has metadata `{type: 6, version: 1, flags: 1}`, token name bytes
`20 e8 00 00`, outer `version: 2`, and `rows: 2, cols: 2`.

| Matrix A input | Returned resource | Native data | `arraylen` |
| --- | ---: | ---: | ---: |
| `1,2` / `3,4` | 130 bytes | 40 bytes | 18 |
| `0,0` / `0,0` | 122 bytes | 32 bytes | 14 |

The resource's `data` field occurs once in the guest Archive flash in each
run. The complete CBOR wrapper does not occur there. This distinction matters
for a native reader: parsing a host transfer wrapper from raw Archive bytes
would be incorrect. The differing data lengths also show that four matrix
elements cannot be treated as four fixed-width host `double` values. The
checked [record](../../demo/flowce/evidence/flowevo-os-matrix-a.json) and raw
[1–4](../../demo/flowce/evidence/flowevo-os-matrix-a-one-four.cbor) and
[zero](../../demo/flowce/evidence/flowevo-os-matrix-a-zeros.cbor) guest
resources retain the exact bytes. These two cases do not define the general
native matrix encoding. Additional 2×2 guest transfers isolated row/cell
order, negative and larger integer tokens, and packed decimal forms
in the [conversion trial](../flowce/xip-os-matrix-conversion.md).
The [A–J name record](../../demo/flowce/evidence/flowevo-os-matrix-names.json)
checks each name token independently against guest OS responses.

## Firmware read path

The [read tracer](../../src/bin/trace_matrix_lookup.rs) reboots the guest with
the controlled 1–4 Matrix A still in Archive, sets a read watchpoint on its
40-byte native payload, and requests that variable through the guest USB
service. It finds the payload in the flash file rather than assuming a fixed
Archive position. On the supplied OS, the first payload byte at guest address
`0x00ffffa8` is read by `ldrb.w` at `0x003ff2be`. The preceding
[instruction trace](../../demo/flowce/evidence/flowevo-os-matrix-read-trace.log)
shows a call at `0x003aa41c` through the stream dispatch at `0x003b0e2e`,
then a copy call at `0x003a2cbc`. This is a read on behalf of USB export,
not evidence that `0x003b0e2e` is a public or stable matrix API.
The `0x00ffffa8` address belongs only to this fresh guest Archive layout.

## Reproduce

From the repository root, with Rust, Python and `cbor2`, the supplied OS
bundle, and sibling `../ti84evo-emu` checkout:

```powershell
python demo/flowce/validate_os_matrix_a.py
```

The validator builds the [probe](../../src/bin/probe_matrix_a.rs) and read
tracer. It provisions two separate guest flash images, sends each CSV through
guest USB, retrieves
Matrix A, checks the typed resource and Archive payload, then stops on the
first native payload read in a fresh guest. It requires zero guest resets for
the transfer. Its disposable flash, states, logs and CBOR files are under
`.build/flowce/matrix-a-validation/`.

## Porting boundary

This is **emulator and supplied-firmware evidence**, not a physical
calculator matrix test. The USB request uses the guest OS. The later
integer conversion does run FlowEVO's private matrix adapter after host
packing, but it still does not fetch an OS matrix from inside the app.
A 1:1 port still needs a verified firmware variable lookup/read contract or
a proven complete Archive parser, the remaining numeric element encodings,
edits and exports back to Evo variables, and a hardware check. The direct
read-only Archive trial covers only the observed integer and packed-decimal
records in the emulator.
The observed Archive offsets are outcomes of these fresh emulator boots,
not addresses for application code to hard-code.
