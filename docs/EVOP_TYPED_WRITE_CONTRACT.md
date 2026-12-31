# Typed RAM write request: proposed format

`sdk/evo_var_write_request.h` defines a **request format**, not an enabled
callback. The EVOP/1 `write_var(name, data, size)` pointer remains null. The
experimental ABI 2 List and AppVar operations remain separate fixture paths.

The 40-byte `EVWR` version-1 header is little-endian. It gives the operation,
OS variable type, RAM storage, expected-state mode, object byte count, scalar
offset, payload lengths, and an explicit 1–8-byte ASCII name. Three reserved
bytes and unused name bytes must be zero. The header is followed by the full
expected object body, then the full desired body; neither may exceed 1,024
bytes. A decoder rejects extra or missing bytes. The combined request limit
is 2,088 bytes.

| Operation | Exact contract |
| --- | --- |
| Create List | Five uppercase letters, RAM and absent expected state, 1–8 little-endian uint16 values in 0–999. An identical existing RAM List is an idempotent retry; any other RAM type/value or Archive name is a collision. |
| Replace one List value | Full expected and desired 1–8-value bodies, same count and zero/nonzero shape, with at most the one indexed element changed. The live body must equal expected, or already equal desired for an idempotent retry. |
| Replace one AppVar byte | ASCII letter-led name of 1–8 letters, digits or underscores; full expected and desired bodies of 33–1,024 bytes; at most one change at body offset 32 or later. The live type and full body must match expected, or already equal desired. |

Only RAM variables are in scope. Python source, Archive creation or replacement,
opaque AppVar creation, resized objects, multiple scalar changes, and a changed
List zero/nonzero token shape are unsupported. Archive names always block a
write to the same name, even if RAM also holds a variable.

The [host model](../tools/evo_var_write_contract.py) parses the wire bytes,
checks types, names, lengths, collisions and expected values, and publishes a
single new object only after all checks pass. It returns `changed` or `already`;
invalid requests raise `ValueError` and current-state conflicts raise
`Conflict`. This models an atomic decision. It does **not** establish that
the OS allocator can publish a newly created List atomically after power loss.
For existing objects, a future guest service must compare the entire body
again immediately before changing the single 16-bit token or AppVar byte.

The format is scoped to OS 7.1.0.4421. A guest implementation still needs to
map the ASCII name to the OS token encoding, validate the live List or AppVar
structure, enforce RAM rather than Archive storage, handle allocator failure
without publishing a partial object, and verify exit/relaunch, USB export,
GarbageCollect and Reset RAM. It must not enable the v1 pointer or claim
hardware support until those checks pass. The host checks are:

```powershell
$env:PYTHONPATH = 'tools'
python -m unittest tools.test_evo_var_write_contract -v
```
