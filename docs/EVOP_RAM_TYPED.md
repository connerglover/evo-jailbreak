# Typed RAM variable reads

`evo_ram_read_typed()` is a bounded, read-only EVOP helper for OS 7.1.0.4421.
It reads two live RAM variable formats through the OS object table:

| Type | Type ID | Returned bytes |
| --- | ---: | --- |
| Python script | `EVO_RAM_VAR_PYTHON` (15) | Source text, without the OS object header |
| List | `EVO_RAM_VAR_LIST` (1) | Little-endian expression tokens, including the `E5` and `D9` delimiters |

Pass a null destination and zero capacity to query the byte length. The
maximum is 8,192 bytes. A list destination must be halfword aligned. A short
or unaligned buffer returns `EVO_PROGRAM_BAD_ARGUMENT` without copying.
Missing or archived variables return `EVO_PROGRAM_UNAVAILABLE`. The caller
must specify a type; names are interpreted by the OS's type-specific rules.
This is a typed slice of a future RAM-variable service, not a decoder for
arbitrary OS types. The runner's `read_var` and `write_var` callbacks remain
null.

`python tools/validate_evop_ram_typed.py` ran a linked program in a disposable
v5 emulator fixture. A RAM `LOADMOD` script produced a green screen, and a RAM
`EVLST` list produced a blue screen. The program checked content, byte lengths,
unknown type, short buffer, and unaligned list buffer. There were no guest
resets or signed-image changes. The validator pins both the fixture SHA-256
and the relocated runner bytes, so an older execution-slot fixture is refused.
Evidence: ignored `.build/evop-ram-typed-65zfifdp/`. This has not run on
hardware.

The attempted OS list-assignment call at `0x0044ba50` reset a disposable
emulator guest before returning (`tools/probe_evop_ram_store.py`). It remains
unsuitable for `write_var`. A safe write callback needs the OS task and object
lifecycle understood and tested independently; no RAM write is exposed here.
