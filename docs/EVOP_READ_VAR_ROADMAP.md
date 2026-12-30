# Typed `read_var` runner candidate

`tools/validate_evop_runner_read_var_capacity.py` builds a disposable
OS 7.1.0.4421 emulator record from source. It keeps the EVOP v1 API table at
32 bytes and fills its existing optional `read_var` slot. Names begin with a
type prefix:

| Prefix | Returned bytes |
| --- | --- |
| `P:` | Source bytes of a named RAM Python script (OS type 15) |
| `L:` | Raw little-endian expression-token bytes of a named RAM list (OS type 1) |

The callback uses the existing bounded typed RAM readers with an 8 KiB result
limit. A null destination and zero capacity query the length. A missing,
archived, or wrong-type variable returns `EVO_PROGRAM_UNAVAILABLE`; invalid
names, short buffers, and unaligned list buffers are refused. `write_var`
remains null. This is a candidate contract for a future runner, not a change
to the current v7 runner.

The source-built candidate is 3,032 bytes, versus 736 bytes for the current
runner. The current 4 KiB record holds the runner at data offset 3,072 and App
information at 3,824, leaving only 752 bytes for code. The guest trial moved
the App information to offset 6,112 and used an 8,192-byte record. A matching
source-built boot hook copied both the larger runner and the moved App
information. The callback's Thumb pointer is `0x201602e9`; its code is copied
to fixed RAM base `0x20160000` at boot. The same v1 Color Toggle carrier still
opened and exited.

The disposable guest refused an absent RAM script, read a transferred RAM
Python script, read a separately transferred RAM list, rejected an archived
Python script and wrong-type/name/buffer controls, and returned Home. Signed
images stayed unchanged. The successful local evidence is
`.build/evop-v8-read-var-b5wqrpmr/summary.json`.

This record was **laid out by the host on disposable emulator flash**. It is
not a guarded transfer package and has no calculator result. A real v8 package
must regenerate Archive targets and stage guards for the larger record,
install the revised boot hook through guest or hardware transfers, and check
GarbageCollect, Reset RAM, and update/removal lifecycle. The current v7
manifest and one-use GD11 recovery must remain unchanged.
