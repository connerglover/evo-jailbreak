---
title: FlowEVO session Archive transport
sidebar_position: 26
---

# Session Archive transport diagnostic

FlowEVO is a TI-84 Evo port of Tommy Bell's FlowCE, written by Codex under
Conner Glover's supervision. This test carries an actual pinned FlowCE v2.4
`session.xw` record through native Archive writes, boots the emulator fresh,
and reads it from mapped Archive using a second native payload. It is a
**transport diagnostic**, not the finished FlowEVO file adapter.

## Reproduce

Prepare the sibling `ti84evo-emu` checkout and the MPY v5 compiler as in
[Phase 3](phase-3.md), then run from the repository root:

```powershell
python -m pip install cbor2 pillow
python demo/flowce/validate_session_archive.py
```

The committed [123-byte session sample](../../demo/flowce/evidence/flowevo-session-record.bin)
was produced by the upstream `save_console_state_smem()` call in the
[RAM session diagnostic](session-ram-diagnostic.md). Its SHA-256 is
`fd6a8adf52cee01bf7590ad90c7da1e32308d26e3b0f78491da39f7a36481186`.
It contains the history `1+1`, `2`, `2+3`, `5`, `(2+3)*2` and a 62-byte
Giac state. The test checks that hash before building anything.

The validator constructs an OS type-18 module called `FESESS0`. Its valid MPY
header is followed by a diagnostic `FEVS` version, length, SHA-256, and the
unmodified session bytes. It builds a small Thumb writer from
[`archive_module_writer.S.in`](../../demo/flowce/archive_module_writer.S.in),
provisions a fresh emulated Evo, sends the writer through guest USB, and runs
it from the Python app. The writer calls the OS Archive create service once
and write service twice. The guest displays
[`NATIVE 0`](../../demo/flowce/evidence/session-archive-native-write.png) with
zero resets.

The validator then boots from the flash **without loading the prior machine
state**. The guest directory lists `FESESS0` in Archive, and guest USB returns
the exact 220-byte module body, including the original 123 session bytes.
Next it sends a new Python program on that fresh boot. Its 112-byte native
reader, built from
[`archive_session_reader.c.in`](../../demo/flowce/archive_session_reader.c.in),
scans mapped Archive for the versioned record, verifies the sample's length
and checksum, and displays
[`NATIVE 123`](../../demo/flowce/evidence/session-archive-native-read.png)
with zero resets. The validator checks both screenshots against the committed
references and saves the trace, CBOR responses, flash, states, and
`summary.json` under ignored `.build/flowce/session-archive-*/`.

## Isolated delete service test

Pass the printed session evidence directory to the next command:

```powershell
python demo/flowce/validate_archive_delete.py .build/flowce/session-archive-XXXX
```

It copies the flash before touching anything. The 40-byte
[`probe_archive_delete.S`](../../demo/flowce/probe_archive_delete.S) calls OS
wrapper `0x0044bcd0` for only the scratch `FESESS0` module. In the recorded
run, the guest showed
[`NATIVE 1`](../../demo/flowce/evidence/archive-delete-native.png), zero
resets, and one traced delete call. `FESESS0` was absent from the directory
after a fresh boot, and the source flash remained byte-for-byte unchanged.
This establishes a native delete operation in the emulator. It does not
establish safe replacement: deleting the only session before a new copy is
verified would lose the save if the write fails.

## Boundary for the full port

The session sample is embedded at build time. FlowEVO's File → Save still
writes to diagnostic RAM, and File → Load still reads that RAM. The reader
uses a mapped-flash scan with a fixed checksum; it is not a discovered OS
lookup API or a mutable file lifecycle. To connect the upstream UI to
Archive, the native adapter must accept variable length records at runtime,
use at least two versioned slots to preserve the last good save, select the
newest intact record, handle duplicate or partial writes, and load the bytes
into owned RAM before calling the upstream session loader. The physical
calculator has not run either direct storage service or this large FlowEVO
image. Address-fixed trial RAM and long-off behavior remain unproven on
hardware.
