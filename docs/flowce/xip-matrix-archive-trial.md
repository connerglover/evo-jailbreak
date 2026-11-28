---
title: Archive matrix import trial
sidebar_position: 56
---

# Archive matrix import trial

FlowCE's original File menu can import a calculator matrix into its editor,
but the earlier Evo `evo_matrix_dims()` and `evo_matrix_element()` adapters
returned no data. This trial gives those adapters a **private FlowEVO
Archive record** so the original import and Giac evaluation path can run in
the emulator. It is an interchange step for later TI file conversion, **not**
an Evo OS matrix-variable reader or a working hardware FlowEVO package.

## Record and packer

[`pack_flowevo_matrix.py`](../../tools/pack_flowevo_matrix.py) takes a
rectangular CSV of finite numbers and emits a `FEFnnns.8mp2` Archive carrier.
It uses the existing CRC-checked FEVN named-file envelope with name `MATA`
through `MATJ`. The inner `EVM1` payload is:

| Offset | Bytes | Meaning |
| ---: | ---: | --- |
| 0 | 4 | ASCII `EVM1` |
| 4 | 1 | Row count, 1–99 |
| 5 | 1 | Column count, 1–99 |
| 6 | 2 | Reserved zero |
| 8 | `rows × columns × 8` | Little-endian IEEE 754 binary64, row major |

The largest payload is 78,416 bytes. The native reader checks the magic,
dimensions, reserved bytes, exact length, cell bounds, and finite values.
The FEVN envelope checks the filename and CRC. The reader caches the record
for the element calls that follow one dimension lookup, avoiding a full
Archive scan per cell. The host packer uses downloaded ID 901 by default;
the guest's own named files use IDs below 900.
The validator also sends a 99×99 all-zero carrier as ID 999 through guest
USB and checks the complete CRC-valid 78,416-byte record in Archive. It
does **not** attempt to insert or evaluate that large matrix in the UI.

For example, save this as `matrix.csv`:

```text
1,2.5
-3,4
```

Then run:

```powershell
python tools/pack_flowevo_matrix.py matrix.csv --name A --output FEF9010.8mp2
```

The output is a transport carrier, not a CE `.8xv` decoder. A future CE
converter can decode its source file and emit this documented `EVM1` payload,
then reuse the same FEVN packaging step. Native Evo OS matrix variables use
a different, still partly unknown encoding; see the
[firmware and USB evidence](../porting/evo-matrix-variables.md).

## Guest result

The [validator](../../demo/flowce/validate_xip_matrix_import.py) packed
Matrix A `[[1,2.5],[-3,4]]`, sent it through guest USB, reinstalled the
OS-owned XIP FlowEVO image, opened its original File menu, and selected
**Matrices [A]–[I]**. The native adapter read FEVN ID 901 once, inserted
`[[1,5/2],[-3,4]]=>a`, and native Giac evaluated it. The
[reviewed screen](../../demo/flowce/evidence/flowevo-matrix-import.png) shows the 2D matrix;
the console history records both the input and result. After a fresh guest
boot, the same Archive carrier remained and the File menu reimported it.
The [machine-readable evidence](../../demo/flowce/evidence/flowevo-matrix-import.json) pins
the image, carrier, edit text, history, and screen pixels.

## Reproduce

Use the Phase 3 ARM/PIC/Newlib setup from the
[XIP scanner trial](xip-scanner-trial.md), then from the repository root:

```powershell
$env:EVO_MAIN_PIC_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_DATA_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_WORK_TRIAL='1'
$env:EVO_MAIN_XIP_RELOC_TRIAL='1'
$env:EVO_MAIN_XIP_SCAN_TRIAL='1'
$env:EVO_MAIN_ON_TRIAL='1'
$env:EVO_MAIN_HEAP_BYTES_TRIAL='200000'
$env:EVO_MAIN_RAM_FILE_TRIAL='1'
$env:EVO_MAIN_ARCHIVE_FILE_TRIAL='1'
python demo/flowce/probe_phase3_guest.py --main-direct
python demo/flowce/validate_xip_matrix_import.py `
  .build/flowce/giac-guest-<printed-run-id>
```

The guest run prints its actual directory. The validator writes disposable
flash, states, carrier, traces, and screenshots there. This evidence covers
one 2×2 matrix, one import route, one evaluation, one fresh-boot reload,
and the maximum carrier transfer.
It does not validate every size or value, native OS matrix interoperability,
matrix export/editing, CE `.8xv` conversion, or physical hardware. FlowCE's
existing `get_timatrix()` also converts each imported value to `float` for
display formatting; its precision needs a separate parity check.
