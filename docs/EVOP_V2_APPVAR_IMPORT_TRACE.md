# RAM AppVar import trace

The OS's native USB transfer creates a 492-byte type-8 `EzDcSave` AppVar in RAM
on the disposable OS 7.1.0.4421 emulator fixture. The EVOP v2 service still
only **updates an existing** AppVar. It does not offer AppVar creation, and this
trace does not change the physical package.

`src/bin/emu_trace_appvar_import.rs` sets one write watchpoint before sending
that synthetic file through the emulator's native `hh01/xfr/var` route.
`tools/validate_evop_v2_appvar_import_trace.py` clones the fixture flash and
checks three stops:

| Watched address | Observed stop | Meaning |
| --- | --- | --- |
| `0x2010272c` | write at `0x003ff304`, LR `0x0044c333` | An earlier transient AppVar body area is filled during transfer. |
| `0x20121730` | write at `0x0044a162`, LR `0x00400b21` | The body moves in the OS heap after import. The caller at `0x00400b20` is a heap shift routine. |
| `0x2017d0e4` | zero write during `Connect::new`, before `put` | This directory-slot watchpoint also catches connection initialization, so it does not isolate registration. |
| `0x2017d0e4`, after an unobserved warmup connection | pointer write at `0x00387644`, LR `0x00387489` during `put` | Disassembly identifies the generic heap allocator, which assigns a body pointer to a heap slot. This is not named-variable registration. |

A breakpoint at `0x004a5bd4` stops before the native variable parser's
type-specific indirect call. In this fixture `r4=0x004a5ad9`, with the heap
slot in `r0`, and the parser then continues to read the variable body. The
callback is part of a USB import state machine. Calling it alone from EVOP
would bypass validation and does not establish a safe create API.

The validator checks SHA-256 of both source and disposable flash after these
runs. Neither changes. The addresses and register values describe this one
fixture; they are not callable API contracts. The generic expression assignment
entry `0x0044c089` still opens `ERROR: DATA TYPE` when given a type-8 or
type-10 allocated body (`docs/EVOP_V2_APPVAR_CREATE_GATE.md`).

Reproduce from a generated disposable AppVar fixture:

```powershell
cargo build --release --bin emu_trace_appvar_import
cargo build --release --bin emu_cancel_appvar_import
python tools/validate_evop_v2_appvar_byte.py
$env:EVO_APPVAR_TRACE_FIXTURE = '.build/evop-v2-appvar-<generated-id>'
python tools/validate_evop_v2_appvar_import_trace.py
python tools/validate_evop_v2_appvar_usb_cases.py
python tools/validate_evop_v2_appvar_import_commit_boundary.py
```

Use the generated directory printed by the fixture validator. In this checkout,
the default is the already generated `.build/evop-v2-appvar-waib382b` fixture.
The USB case validator uses the same generated fixture. It transfers a RAM
AppVar twice under the same name; policy 1 leaves one type-8 entry with the
second payload and changes no flash during the second transfer. A separately
created 1,024-byte RAM AppVar exports byte-for-byte intact, with signed images
and active Archive payloads unchanged. These are OS native-transfer behaviors,
not proof that a guest callback can safely create or replace a variable.
The earlier Archive collision fixture shows ordinary policy-1 RAM transfer
retires a same-name archived AppVar. An SDK create callback must check that
collision *before* allocation so it cannot retire user Archive data.

`tools/validate_evop_v2_appvar_import_commit_boundary.py` sends a 1,024-byte
synthetic AppVar and cancels the emulated USB transfer at three points. After
900 data bytes, and after all data bytes but before Kermit `Z`, the AppVar is
absent from the directory. After `Z` is acknowledged but before `B`, one RAM
AppVar exists and exports the exact body. Signed images and active Archive
payloads match the starting fixture in all three cases. This locates the
native transport's *observed* visibility boundary; it does not prove that an
interrupted guest-side allocation rolls back. The earlier v2 update lifecycle
test covers GC/Reset survival of a USB-created AppVar, not a guest-created one.

**Create gate:** identify the named-variable registration call and its exact
arguments, or a narrower OS entry that imports a bounded native body without
USB. Then a disposable guest must prove duplicate RAM and Archive name
refusal, bounded length and type, rollback after interrupted allocation,
read-after-create, GarbageCollect and Reset RAM lifecycle, v1 compatibility,
and no signed-image or Archive changes. Until those tests pass, the v2 API
must refuse AppVar creation instead of invoking the expression assignment
route or leaving an unregistered heap allocation.
