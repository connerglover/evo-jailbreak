# Exact Archive module preflight control

OS 7.1.0.4421 emulator evidence only. This is a host-seeded import control,
not an installer or a calculator hardware result.

`python tools/probe_archive_native_exact_preflight_guest.py` places two tiny
Python modules in a copied Archive image. A 2,432-byte RAM controller first
calls a 256-byte native read-only preflight. That payload compares both full
module records, including headers, byte-for-byte against pinned literals.
The controller imports neither module unless the native result is `42`.

The pinned rerun is `.build/archive-native-preflight-ccuhf180/summary.json`:

| Archive input | Calculator screen | Persistent flash |
| --- | --- | --- |
| Both expected modules | `PREFLIGHT 42`, `IMPORTA`, `IMPORTB` | Unchanged |
| First module body changed, same size | `REFUSE 45`; no import output | Unchanged |
| Second module body changed, same size | `REFUSE 45`; no import output | Unchanged |

All three cases requested zero guest resets, retained the stock signed images,
and passed pinned screenshot hashes. This establishes that a small native
preflight can gate later Archive imports, including a changed second module
before the first one runs. The earlier pure Python `open()` probe could not
read these module sources.

This control embeds every expected byte of two tiny records. Copying that
method directly to full installer modules would make the RAM controller much
larger; a bounded digest implementation or another exact authenticated
manifest is needed before extending it to the guarded stage package. No stage
guard was weakened or full installer sequence executed here.
