# Bounded RAM AppVar read

`sdk/evo_ram_appvar_read.h` adds `evo_ram_read_ezdc_save()` for the exact
492-byte RAM `EzDcSave` body observed on OS 7.1.0.4421. It reads the live OS
object table, verifies the name and object shape, and copies the full body.
A null destination with zero capacity queries the length. A short buffer or
different name is refused before copying. A missing RAM object is unavailable.
It does not allocate, modify, or register a variable. The EVOP v1 `read_var`
and `write_var` callbacks remain null.

`python tools/validate_evop_ram_appvar_read.py` builds a carrier and runs it
against a disposable emulator image with a host-laid experimental runner.
The guest read matched all 492 bytes of a native RAM AppVar export. The
short-buffer and wrong-name cases refused. After OS GarbageCollect, the same
guest read and native export matched; Reset RAM removed the AppVar and the
guest returned `UNAVAILABLE`. The active Archive payloads and signed images
stayed unchanged. Evidence is in the ignored
`.build/evop-ram-appvar-read-snanxx3w/summary.json` and screenshots.

This is one fixed EasyData shape, not a general AppVar parser or a hardware
result. It does not establish behavior for same-name RAM/Archive collisions,
other AppVar sizes, or mutable RAM while a read is in progress.
