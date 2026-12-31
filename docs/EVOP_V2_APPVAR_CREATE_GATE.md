# RAM AppVar creation gate

The EVOP v2 callback can update one guarded byte of a live RAM `EzDcSave`
AppVar. It cannot safely create that AppVar yet. No create capability is
advertised to guests or included in the calculator package.

`tools/probe_evop_v2_appvar_create_slot.py` runs two disposable emulator cases
on OS 7.1.0.4421. Both use the same 492-byte zero-filled AppVar body that the
native USB transfer test accepts. The first case calls the OS heap allocator,
fills that body, and stops before name assignment. It returns to the guest
without a reset; no named AppVar appears. The second reaches the known OS
assignment entry at `0x0044c089`. That call does not return: the OS opens
**ERROR: DATA TYPE**, and the native directory still has no AppVar. A scratch
marker in saved emulator SRAM proves the assignment call was reached. Neither
case changes Archive records or signed OS images. The provisional heap
allocation remains in the discarded test state; no rollback path is verified.
Trying allocation kind 8 or 10 gives the same result.

To reproduce, build the state reader and run both candidate types:

```powershell
cargo build --release --bin emu_dump_ram
python tools/probe_evop_v2_appvar_create_slot.py
$env:EVO_APPVAR_ALLOC_KIND = '8'
python tools/probe_evop_v2_appvar_create_slot.py
```

Evidence for kind 10: `.build/evop-v2-appvar-create-slot-d_fxa6aq/summary.json`.
Evidence for kind 8: `.build/evop-v2-appvar-create-slot-phod6jz0/summary.json`.
The OS USB transfer path does create the synthetic RAM AppVar, as the v2 byte
update test proves. The generic expression assignment call used by the RAM
List helper is not a verified AppVar creation route. The next gate is to
identify the OS native-variable import or allocation-and-registration route,
then validate name and type collisions, size limits, rollback after an
interrupted create, GarbageCollect, Reset RAM, and v1 guest behavior on a
source-built runner. Hardware is out of scope for these probes.

For small persistent App-owned values in the emulator, use the separate
banked Archive save API described in `docs/EVOP_BLOB_SAVE.md`. It has a bounded
1,020-byte format, collision refusal, staged-write recovery controls, and
GC/Reset RAM checks. It stores archived Python variables, not native OS
AppVars, and does not satisfy this type-8 create gate.
