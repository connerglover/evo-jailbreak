# EVOP v3 typed RAM write guest control

This is an **emulator-only, opt-in prototype** for OS 7.1.0.4421. The packaged
runner and calculator installer do not expose this callback. The v1 `write_var`
pointer stays null, and the v2 callback table remains a prefix of the v3 table.

The guest runner advertises `EVO_PROGRAM_ABI_V3` and two capability bits in
`sdk/evo_program_v3.h`. A program sends the packed EVWR v1 request from
`sdk/evo_var_write_request.h` through `evo_write_request_v3`. The wrapper checks
the API and request spans and alignment before reading either header. The guest
checks the request length, exact expected body, target type, RAM residency, object
shape, and active Archive name collision before writing one scalar:

| Operation | Current guest limit | Write |
| --- | --- | --- |
| `REPLACE_LIST_ONE` | Existing RAM list, five uppercase name characters, 1–8 integers in 0–999 with unchanged token shape | One 16-bit list token |
| `REPLACE_APPVAR_ONE` | Existing RAM `EzDcSave` with its observed 492-byte OS shape; payload offset 32–491 | One byte |

Both operations compare the complete live body with the caller's expected
body immediately before the scalar write. A matching replacement returns `0`
without writing; a successful change returns `1`. Malformed requests return
`EVO_PROGRAM_BAD_ARGUMENT`; stale or missing targets return
`EVO_PROGRAM_UNAVAILABLE`. `CREATE_LIST`, Archive writes, and arbitrary AppVar
names are refused. This callback is not yet a general RAM variable service.

Run the disposable control with:

```powershell
python tools/validate_evop_v3_evwr_guest.py
```

The control builds a separate source-generated runner and flash image. It
checks invalid and misaligned pointer, malformed, stale, and create refusals;
native exports showing exactly
one List token and one AppVar byte changed; GarbageCollect preserving both RAM
values; Reset RAM removing both; and unchanged Archive payloads and signed
images. It does not use the physical calculator or produce installer stages.
