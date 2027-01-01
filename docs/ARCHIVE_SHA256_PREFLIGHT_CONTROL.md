# SHA-256 preflight for full-size Archive modules

OS 7.1.0.4421 emulator evidence only. This control uses host-seeded Archive
records on a disposable flash copy. It is not a calculator installer.

`python tools/probe_archive_sha256_preflight_guest.py` creates two Python
modules with 12,626- and 12,820-byte source files. Their complete Archive
records are 12,704 and 12,900 bytes. A 4,858-byte RAM controller calls an
864-byte native SHA-256 implementation before importing either module. The
native code reads each full module record, including its header, and compares
the result with the two digests embedded in its small constant table. It does
not embed the module bodies.

The pinned emulator run is
`.build/archive-sha256-preflight-n_94p0k7/summary.json`:

| Archive input | Screen | Persistent flash |
| --- | --- | --- |
| Both expected modules | `PREFLIGHT 42`, `IMPORTA`, `IMPORTB` | Unchanged |
| First module body changed, same size | `REFUSE 45`; neither import ran | Unchanged |
| Second module body changed, same size | `REFUSE 45`; neither import ran | Unchanged |

All three cases had zero guest resets, unchanged signed images, and pinned
screen hashes. The host also pins the compiled native payload SHA-256. This
establishes a size-efficient guest-side integrity gate for two archived module
records at roughly the size of the first two combined stage programs.

The stage-builder's current all-payload guard still creates a self-reference
when a stage lives in Archive. This control does not change that guard or run
any installer stage. A complete one-click package still needs a narrowly
scoped installer-module exception, layout validation, stage and journal
execution, and reset continuation, all tested separately from hardware.
