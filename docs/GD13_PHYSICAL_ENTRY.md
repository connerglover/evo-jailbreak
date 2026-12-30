# GD13 entry candidate

`tools/run_gd13_physical_entry.py` is a disabled, single-stage continuation
candidate. It pins the physical GD12 boundary SHA-256
`55f3d4a94f7dcae6860443856be7d5e40f5f809afd9dbf7e689674a04782be39`
and rechecks the reviewed offline GD13 controller, source-generated GDBK13
probe, packaged GD13 writer, device identity, and 13 visible Archive exports.

The intended one-use sequence is `GDNEXT77`, `GDBK13 42`, a fresh 13-export
comparison, a durable entry lock plus claim and evidence marker, one GD13
writer, `NATIVE 42`, then `GDNEXT78` and another export comparison. All four
result screenshots need matching OCR, hashes, and ordered USB transport
events. A timeout or unexpected result after the claim leaves the claim in
place; it cannot be treated as proof that the writer did or did not run.

Both `ENTRY_PHYSICAL_ENABLED` and `PHYSICAL_WRITER_ENABLED` are `False`.
The default command prints read-only status and does not open a port:

```powershell
python tools/run_gd13_physical_entry.py
```

`python tools/validate_gd13_physical_entry_guest.py` uses disposable guest
flash and a guest-only transport. It checks GD13's exact 256-byte write,
normal postflight, stale and wrong-status refusals, wrong-token and replay
refusals, and claim retention after an ambiguous writer. The guest bridge
models device info, 13 exports, and named RAM cleanup; it does not establish
physical serial timing or hardware safety. No GD13 calculator writer was run.

Independent review of this new entry and the GD12 parent is required before
either physical flag is changed. The fixed entry lock and GD13 evidence paths
must be checked again immediately before any such use.
