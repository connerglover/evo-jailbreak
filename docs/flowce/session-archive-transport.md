---
title: FlowEVO session Archive transport
sidebar_position: 26
---

# Session Archive transport diagnostic

FlowEVO is a TI-84 Evo port of Tommy Bell's FlowCE, written by Codex under
Conner Glover's supervision. This test carries an actual pinned FlowCE v2.4
`session.xw` record through native Archive writes, boots the emulator fresh,
and reads it from mapped Archive using a second native payload. A later
diagnostic also connects the running upstream `main1()` file calls to
two Archive session slots. Both experiments remain emulator-only.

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

## Live upstream `session.xw` save and fresh-boot restore

The guarded [`phase3_main_archive.c`](../../demo/flowce/phase3_main_archive.c)
adapter accepts the original `save_console_state_smem()` bytes at runtime. It
writes a versioned, length-bounded, CRC32-protected record to whichever of the
two `FESESS0`/`FESESS1` Archive modules does **not** contain the newest valid
record. Before reusing that target slot, it deletes that slot's old module
through the OS service; it never deletes the latest valid slot first. On load,
it chooses the highest-generation valid record and copies the bytes into RAM
for the original FlowCE session loader. Its metadata scan and OS service call
signatures are specific to the supplied OS 7.1.0.4421 emulator build.

After building the [Phase 3 prerequisites](phase-3.md), run from the project
root in PowerShell:

```powershell
$env:EVO_MAIN_RAM_FILE_TRIAL='1'
$env:EVO_MAIN_RAM_RESTORE_TRIAL='1'
$env:EVO_MAIN_ARCHIVE_FILE_TRIAL='1'
python demo/flowce/probe_phase3_guest.py --main-direct
python demo/flowce/probe_main_session_archive.py '.build/flowce/giac-guest-XXXX'
```

Replace `XXXX` with the evidence directory printed by the first command.
The first command sends the large, address-fixed image and `XIPLONG` launcher
through guest USB, opens SmartPad, and exercises upstream expression entry,
Factor, symbolic math, graph, pan, zoom, trace and table. Its original
`write_file("session.xw", …)` calls save six generations to Archive. The
second command checks both active slots and CRCs, copies the final flash,
boots **without a saved RAM state**, resends the launcher through guest USB,
and opens SmartPad. It inspects the linked native counters and guest RAM,
checks the exact restored history, then exercises upstream Quit, the original
SmartPad screen, Home and reopen. It also corrupts the newest slot **in a copy
of emulator flash**, boots again, and verifies the older intact session is
loaded. All run logs, screenshots, flash images and `archive-fresh-summary.json`
remain in the ignored evidence directory.

In the recorded run, the slots held generations 5 (171 bytes) and 6
(199 bytes). Fresh boot loaded generation 6 once, with zero fresh-boot saves,
and restored all 11 history rows from `1+1` through `plot(X^2+1)`. Quit and
reopen returned to the original SmartPad with zero AIRCR resets. After the
newest slot's data was corrupted, fresh boot loaded generation 5 and restored
its nine rows. The executable image remained byte-for-byte intact at its
linked Archive address after the six saves. The compact checked
[result summary](../../demo/flowce/evidence/flowevo-main-archive-summary.json)
and [restored](../../demo/flowce/evidence/flowevo-main-archive-restored.png)
and [fallback](../../demo/flowce/evidence/flowevo-main-archive-fallback.png)
screens are committed; the validator checks the full native state rather than
inferring hidden history rows from these screenshots.

## Boundary for the full port

The two-slot adapter is a diagnostic, not an established hardware storage
contract. It scans a 4 MiB mapped-flash window and calls firmware service
addresses inferred from OS disassembly and emulator traces. The provided
firmware supports the existence of Archive metadata and create/write/delete
wrappers, but these exact calls, replacement behavior, and recovery outcomes
have only run in the emulator. A CRC-corrupt latest slot was tested; an
interrupted flash write, power loss during replacement, Archive capacity
pressure and OS garbage collection were not. The main image still uses
address-fixed code and RAM/heap/stack regions **not reserved by the OS**. The
physical calculator has not run this large image or these direct storage
calls; do not transfer this trial to it. The hardware-safe loader, owned RAM,
firmware-service contract, broader file types and CE parity remain open.
