# Resident recovery before final staging

The existing GCFIXD Home callback can see an archived EVCKPA checkpoint
after Reset RAM. Transferring that checkpoint before EVSA is unsafe when EVSA
is also transferred early: the callback writes unheaded staging bytes before
EVSB has been transferred. The next Archive allocation can overlap those
bytes; see [RESIDENT_EARLY_CHECKPOINT.md](RESIDENT_EARLY_CHECKPOINT.md).

The disposable emulator prototype transfers `EVCKPA`, `EVSB`, `EVSC`, `EVSD`,
then `EVSA`, with an OS Reset RAM after **each** transfer. The runner processes
EVSA first, so the first four resets return Home with marker `0x5f` and no
Archive writes. The final reset invokes a guarded EVSA payload that verifies
the active EVSB–EVSD record names, types, lengths, statuses, and full-record
FNV fingerprints, then checks the 6,144-byte target against canonical
256-byte block fingerprints or erased blocks. It also checks the 44-byte
header span is erased. Only then may the first stage write flash. The gate is
designed to accept an already completed prefix of blocks after an interrupted
install; that interruption path needs a separate validation run.

Run `python tools/validate_resident_full_module_gate.py` for the positive
sequence and two refusal controls. The validator host patches only a
disposable emulator flash fixture: it replaces GCFIXD's last 2,720-byte
runner segment and transfers a locally built EVSA wrapper. It does not modify
the calculator package, the signed images, or any physical device. The
guarded native EVSA is 3,748 bytes and fits the resident 4,000-byte decoder
buffer; the runner still fits the existing boot copy length. The generated
wrapper and fixture live under `.build/` and are **not hardware artifacts**.

The test asserts that the first four resets leave Archive and signed flash
unchanged, and that the final reset activates a GCFIXC record byte-for-byte
equal to an independent completed control. A damaged EVSB record and an
occupied target byte must each return Home with distinct rejection markers
and no callback flash writes. This is an emulator proof of the ordering and
preflight, not physical validation or an installation instruction.
The asserted result is saved in
`.build/resident-full-gate-validation-wknp11jq/summary.json`.

The fingerprints detect accidental corruption under the pinned package and
OS fixture; they are not a signature or a security boundary. The remaining
work is to integrate an equivalent gate into the package builder, verify
interrupted block writes and power-cycle recovery, and then establish a
separate hardware test gate.
