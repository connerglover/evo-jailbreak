# Raw Archive payload loader control

This is a disposable OS 7.1.0.4421 emulator control, not an installer or a
calculator package. Run `python tools/probe_raw_archive_payload_loader_guest.py`.
The pinned rerun is `.build/raw-archive-loader-t4lsu_bc/summary.json`.

The host seeds two type-17 Archive records, each containing roughly 3 KiB of
harmless Thumb code encoded as a Python byte literal. A 1,212-byte native
controller in one 6,118-byte RAM Python program scans the Archive header
chain, requires one active record of each expected name, and verifies SHA-256
of both complete data-plus-header records. It decodes each payload to
`0x20173000`, uses `dsb; isb`, and calls it through a Thumb pointer. The two
functions return different success values, so the controller reaches its final
`NATIVE 42` only after both calls. This avoids importing either full-size
Python module or creating another MicroPython native trampoline.

The valid case returned `NATIVE 42`. Changing one encoded byte in either
carrier, without changing its size, returned `NATIVE 45` before execution.
All three guest runs requested zero resets and left the full persistent flash
region and signed images unchanged. Native payload and screen hashes are
pinned in the validator. A host-seeded duplicate active carrier caused the
OS USB transfer to return `Remote("BZ")`; the native duplicate-name refusal
branch was **not** guest-exercised.

The `0x20173000` scratch address is borrowed from the EVOP runner's tested
fixed RAM load address. This control returned to the Python shell, but it does
not prove that scratch is safe during first-Home boot or alongside the active
runner. The earlier resident stage runner used a smaller stack buffer at a
different phase. Buffer lifetime and overlap require a separate emulator
control before installing real stages.

The current combined stage builder fingerprints every Archive payload. A
stage placed inside one of these carriers would therefore include a guard for
its own source bytes. This control does not change that guard and runs no
flash-writing stage. A future installer needs a narrow, opt-in carrier-body
exclusion while keeping all headers and user payloads guarded, plus the
native full-record SHA-256 and unique-name checks before executing a stage.
