# EVOP v1 optional-service guards

The v1 API table has an optional `read_var` pointer and an optional
`write_var` pointer. The current runner sets both to null. Programs should use
`evo_read_var()` and `evo_write_var()` rather than dereferencing these fields.
The wrappers now check the API magic and the table's reported size before
reading either function pointer. A short or incompatible table returns
`EVO_PROGRAM_UNAVAILABLE` without calling an address outside the table.

`python tools/validate_evop_abi_guard.py` builds the current runner and two
EVOP programs from source on disposable emulator flash. The ABI probe checks
the current null services, a wrong magic value, and sizes ending one byte
before each optional pointer. It exits to Home. The existing Color Toggle
program then opens and exits through the same runner. The signed images remain
unchanged. Evidence: ignored `.build/evop-abi-guard-3vbf12zv/summary.json`.

The public v1 struct and the runner binary are unchanged; the source-built
runner remains 736 bytes, SHA-256
`d85c0aa263ac51e35ffa1ddd29db67601c21fd77e661886decbf9cdac38369c7`.
Its extension slot has 752 bytes before the App
information block. An exploratory direct RAM Python-source reader compiled
to 1,344 bytes and introduced an absolute function-pointer relocation, so it
cannot be added to that slot by simply filling `read_var`. A service-bearing
runner needs a different code placement and a deliberately specified variable
format. This experiment does not provide `read_var` or `write_var`, and no
hardware test was performed.
