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
256-byte block fingerprints or erased blocks, including a bit-compatible
partial first EVSA block. It also checks the 44-byte header span is erased.
Only then may the first stage write flash.

Run `python tools/validate_resident_full_module_gate.py` for the positive
sequence and two refusal controls. The validator host patches only a
disposable emulator flash fixture: it replaces GCFIXD's last 2,720-byte
runner segment and transfers a locally built EVSA wrapper. It does not modify
the calculator package, the signed images, or any physical device. The
guarded native EVSA is 3,808 bytes and fits the resident 4,000-byte decoder
buffer; its Archive record is 15,309 bytes, 240 bytes larger than the first
full-gate prototype. The runner still fits the existing boot copy length.
The generated wrapper and fixture live under `.build/` and are **not hardware
artifacts**.
`python tools/build_resident_full_gate_candidate.py` assembles the same
source-generated GCFIXD data/header, guarded EVSA source and wrapper, and the
four other wrappers into a temporary `.build/resident-full-gate-candidate-*`
directory. Its manifest explicitly marks the candidate emulator-only. The
current candidate is
`.build/resident-full-gate-candidate-7beb9inf/candidate.json`.

The test asserts that the first four resets leave Archive and signed flash
unchanged, and that the final reset activates a GCFIXC record byte-for-byte
equal to an independent completed control. A damaged EVSB record and an
occupied target byte must each return Home with distinct rejection markers
and no callback flash writes. This is an emulator proof of the ordering and
preflight, not physical validation or an installation instruction. The
asserted result is saved in
`.build/resident-full-gate-validation-sgltihvu/summary.json`. Fresh emulator
boots immediately before and after EVSA preserve Archive or activate GCFIXC,
respectively. The 128-byte interrupted-block and cold-activation branches
produce signed-plus-Archive bytes identical to the Reset RAM success branch.

The fingerprints detect accidental corruption under the pinned package and
OS fixture; they are not a signature or a security boundary. The remaining
work is to integrate this gate into the normal package builder, test more
interruption positions, and then establish a separate hardware test gate.
