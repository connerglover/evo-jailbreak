# Archive resident Home icons (guest experiment)

`tools/build_evop_home_runtime_guest.py` builds a disposable GCFIXC variant that
loads the active `CTICON` and `GPICON` EVIC/1 Python variables from Archive on
boot. Both records must be present, valid, and uniquely named. The loader checks
their Archive headers, Python wrappers, EVIC dimensions, CRC32, and selected
versus idle accent. It converts the 12×12 pixels to 64×64 Home icon assets in
RAM. If either record fails validation, both icons use the built-in fallback
pair. This prevents a mixed icon pair after a partial replacement.

The guest Home provider changes the accent with selection. It also repaints the
two RAM assets when Home replaces the tiles with stock artwork during a redraw.
The icon files remain ordinary Archive variables: a guest USB delete or
replacement takes effect on the next boot without rebuilding GCFIXC.

Run the disposable emulator check with:

```powershell
python tools/validate_evop_home_runtime_guest.py
```

The check transfers EVIC files with the guest USB protocol and verifies exact
selected and idle pixels, replacement, missing and damaged record fallback,
GarbageCollect, Reset RAM, cold boot, App launches, Apps-list access, active
Archive hashes, and unchanged signed images. Its summary is written under
`.build/evop-home-runtime-*/summary.json`. This is emulator evidence only; no
calculator installation package is produced.

The separate `tools/validate_evop_home_evic_scan_capacity.py <fixture>`
control appends ordinary Archive records until the chain has 66 headers,
cold-boots that disposable flash, and checks both selected/idle art and the
runtime decoder's RAM output. It covers the former 64-header scan boundary;
the source fixture is an output directory from the command above. This does
not test a 43-stage installer or the calculator's physical Archive limit.
The older 64-record decoder fixture fails this control at the first icon's
pixel 411, so the capacity check detects the original fallback behavior.

`tools/validate_evop_home_evic_gc_capacity.py <fixture>` adds one retired
filler record to a 68-record chain and runs the OS GarbageCollect command in
the emulator. The resulting 67 active records retain their hashes. On a cold
boot, both icon states, both example launches, and the Apps list pass; signed
images remain unchanged. Evidence is written under
`.build/evop-evic-gc-capacity-*/summary.json`. This tests a large Archive
chain with ordinary filler records, not a full installer or hardware.

## Integration boundary

This runtime icon GCFIXC and the 7,168-byte auto-EVOP/stage-resume GCFIXC are
separate, mutually exclusive guest variants. They have not been linked or
validated together. Passing each variant's own tests does not establish a
combined icon, GC, and installer lifecycle. The builder verifies that the
pinned physical GCFIXC SHA-256 remains
`bfc9624bc997d9a5e4c32fcc44a8c7ea72968eb91b069c3b40513fd5a0a913ba`.
