# EVOP write service boundary

EVOP ABI 1 reserves `write_var(name, data, size)` in
[`sdk/evo_program.h`](../sdk/evo_program.h). The runner currently supplies a
null pointer, and `evo_write_var()` returns `EVO_PROGRAM_UNAVAILABLE` before
calling it. `sdk/examples/abi_guard.c` tests the null, short-table, and
invalid-ABI refusals. A typed RAM `read_var` callback exists in the newer
runner; `tools/validate_evop_runner_read_var_capacity.py` checks that its
`write_var` pointer remains null.

| Request | Current opt-in route | Boundary |
| --- | --- | --- |
| Read a live RAM Python source or list token stream | `evo_ram_read_typed()` | Read only; requires type and buffer bounds. |
| Create a five-letter RAM integer list, 1–8 values in 0–999 | `evo_ram_create_small_int_list()` | OS 7.1.0.4421 only; call on a key callback and return `EVO_PROGRAM_EXIT` immediately after creation. |
| Replace values in an existing RAM integer list | `evo_ram_list_replace_small_ints()` | Exact expected contents, same element count and zero positions; no allocation. |
| Replace one existing RAM List value through opt-in ABI 2 | `evo_write_typed_v2()` | List capability and operation 1 required; guest fixture only. |
| Replace byte 200 in an existing RAM `EzDcSave` AppVar through opt-in ABI 2 | `evo_write_appvar_byte200()` | AppVar capability and operation 2 required; guest fixture only. |
| Replace one checked payload byte in an existing RAM `EzDcSave` AppVar through opt-in ABI 2 | `evo_write_appvar_byte_at()` | AppVar-offset capability and operation 3 required; body offset 32–491, guest fixture only. |
| Write arbitrary bytes, Python source, an archived variable, or a list with a changed shape | No service | Return `EVO_PROGRAM_UNAVAILABLE`; do not reinterpret bytes as OS tokens or call the list helpers. |

The create route's no-breakpoint emulator check is
`tools/validate_evop_ram_list_unbroken.py`: directory/export, second launch,
GarbageCollect, then Reset RAM removing the RAM list while the App remains
able to recreate it. The existing-list update check is
`tools/validate_evop_ram_list_replace_general.py`: guarded refusal, stock
native export, exit, and relaunch. GarbageCollect and Reset RAM remain
untested for that update helper. These controls do not establish a general
writer or calculator hardware behavior.

## Gate for a general callback

The [proposed typed RAM request](EVOP_TYPED_WRITE_CONTRACT.md) now fixes a
versioned wire format, three bounded operations, expected-value and collision
rules, and a host-only refusal model. It does not enable a guest callback.

Keep the ABI 1 table layout and null callback until a guest implementation
validates this typed request against the live OS object and demonstrates its
write and failure lifecycle. The current `name,data,size` signature does not
say whether `data` is Python source, an OS expression token stream, a native
transfer record, or raw bytes. The proposed envelope resolves that ambiguity
for three operations, but a future ABI entry and result codes still need guest
validation before any callback is enabled.
ABI 2 keeps the v1 `write_var` slot null and gates its experimental typed
operations independently; it does not supply a general create or update
service.

For each supported type, require disposable guest checks for malformed names,
lengths, collisions, interrupted writes, native USB directory/export,
repeated App launch and exit, GarbageCollect, and Reset RAM. Reset RAM should
remove RAM variables while the App remains usable. Check active Archive
payload hashes and signed images across compaction; raw Archive byte equality
is not expected because records move. Only after these controls pass should a
guarded calculator trial check OS 7.1.0.4421, current backup, fresh Archive
layout, the same lifecycle, and recovery from a failed stage. Emulator results
and calculator results must be recorded separately.
