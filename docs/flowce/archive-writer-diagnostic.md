---
title: FlowEVO native Archive writer diagnostic
sidebar_position: 25
---

# Native Archive writer diagnostic

FlowEVO is a port of Tommy Bell's FlowCE written by Codex under Conner
Glover's supervision. This diagnostic establishes an **app-initiated native
Archive write path** on Evo OS 7.1.0.4421 in the emulator. It does not yet
persist FlowEVO sessions or provide a general native file API.

## Reproduce

From the repository root on Windows, with the sibling `ti84evo-emu`
checkout, the supplied OS bundle, Arm GNU Toolchain, Rust/Cargo, and Python:

```powershell
python -m pip install cbor2
python demo/flowce/validate_archive_writer.py
```

The script builds [`probe_archive_writer.S`](../../demo/flowce/probe_archive_writer.S)
into `ARCWRIT.py`, provisions a fresh emulated unit, sends the program through
guest USB, runs it in the Python app, and boots the modified flash with **no
saved machine state**. It downloads the fresh boot's variable directory and
the archived list through guest USB, checks the `mem: true` Archive flag and
the list body, and writes an ignored evidence directory under `.build/flowce/`.
The Python installer is generated only for the emulator test; there is no
hardware installation package from this diagnostic.

## Firmware path and observed result

The OS's Memory Management → Lists → Archive action for a RAM list enters
nonsecure function `0x0044ddf8`. The captured UI invocation called wrapper
`0x0044bcc6` once and `0x0044bcbc` twice. These dispatch through the
firmware's nonsecure service table at `0x2009b100` to service indices `0x3a`
and `0x3b`. The first call created a partial Archive record; the two writes
filled an eight-byte prefix and a 28-byte list body. A partial 43-byte flash
change did **not** appear as a retained variable on a fresh boot. The complete
79-byte change did. The fixed record is the OS's own encoding of the list
`FLTMP = [42, 17]`, including its private-use token name.

The native payload follows that observed call sequence and checks every
return value. In the recorded fresh-unit run, the guest Python shell showed
[`NATIVE 0`](../../demo/flowce/evidence/archive-writer-native-run.png), the
trace entered `0x0044bcc6` once and `0x0044bcbc` twice, and the emulator
reported zero AIRCR resets. A fresh boot listed `FLTMP` as archived (28-byte
body), and USB readback returned the encoded values 42 and 17. The run's
`summary.json`, full native trace, flash image, CBOR responses, and screenshot
are in ignored `.build/flowce/archive-writer-*/`.

This is evidence for firmware entry points and an emulator execution path.
The calculator's physical Archive UI and its flash endurance have not been
tested with these direct calls. The service signatures, error behavior,
allocation rules, replacement and deletion behavior, interrupted-write
recovery, and size limits remain to be established before using this path for
FlowEVO sessions. The existing [session adapter](session-ram-diagnostic.md)
still lives in RAM; this fixed list is separate from `session.xw`.

A later [session Archive transport diagnostic](session-archive-transport.md)
used the same service sequence to retain an actual upstream FlowCE session
record inside a type-18 module and read it natively after a fresh emulator
boot. The session File menu is still not connected to Archive.
