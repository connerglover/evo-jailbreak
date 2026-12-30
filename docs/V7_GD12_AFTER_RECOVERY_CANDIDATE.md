# GD12 after the distinct GD11 recovery

Status: **offline candidate only**. `tools/run_gd12_from_recovery_candidate.py`
has `PHYSICAL_GD12_ENABLED = False` and no port or writer CLI. Running the
file prints read-only status. It has not written GD12 on the calculator.
`tools/run_gd12_recovery_usb_entry.py` also has
`ENTRY_PHYSICAL_ENABLED = False`. Its exact controller/validator SHA-256 pins
and arm token do not dispatch a physical write while either flag is false.

The candidate starts from the separate, completed `GDR11` recovery
certificate. `tools/validate_gd12_recovery_parent.py` verifies that
certificate, its one-use claim and marker, original ambiguous GD11 evidence,
screen OCR and hashes, and transport event chronology. The candidate never
appends a forged result to the original GD11 journal.

| Guard | Required result |
| --- | --- |
| Package | v7 zip and independently regenerated `GDBK12`; packaged `stage-12-data.py` |
| Device | Same identity as the GD11 recovery certificate |
| Before writer | Fresh `GDNEXT 76`, then `GDBK12 42`, each with a matching result screen and transfer/run/capture events |
| Archive | All 13 visible archived variables re-exported before and after the probes, and after the writer |
| RAM | Only the current probe/writer present, then explicit cleanup before continuing |
| Intent | Separate one-use GD12 marker and claim, created and flushed before calling the writer |
| After writer | `NATIVE 42`, then fresh `GDNEXT 77`; any ambiguous result leaves the intent in place |

The fixed future claim is
`.build/usb-control/v7-hardware-probe-2026-12-29-a/GD12-after-GDR11-one-use-claim.json`.
Its evidence directory is
`.build/usb-control/v7-gd12-after-gdr11-2026-12-30-a`.
The controller refuses an existing claim, boundary, or evidence directory.
No GD12 claim or evidence directory existed at the last read-only status
check. An interrupted attempt must be reconciled from its saved state; do
not delete or replay its intent.

The source-derived `GDBK12.py` was generated with
`python tools/build_resident_v7_block_probe.py 12 .build/v7-next-block-probe-12-offline`.
Its SHA-256 is `ec112c91d392cba338d22480e4cf8597e6a655d6a712d88d6374811f4a980ff8`.
The packaged GD12 writer SHA-256 is
`dfcde05a5714b2e31d65832b9f2f9647a0ae3e3263d11d10b24cd4afb2840579`.
The candidate rebuilds the read-only probe independently before use.

## Evidence and review

`python tools/validate_gd12_from_recovery_candidate.py` uses the current
saved GD11 boundary and screenshots from a **disposable GD12 guest**. Its
injected fake backend passed `GDNEXT 76`, `GDBK12 42`, modeled `NATIVE 42`,
`GDNEXT 77`, and 13-export gates. It refused wrong parent/package, identity,
status, block, backup, stale or tampered screen, missing or extra transport
event, prior intent, and replay. An ambiguous fake writer kept the one-use
claim. The separate disposable guest execution in
`tools/validate_gd12_continuation_guest.py` reported an exact 256-byte GD12
flash delta and unchanged signed region. These are emulator and fake-backend
results; they do not establish the physical USB timing or Archive state.

`python tools/validate_gd12_recovery_entry_guest.py` additionally ran the
fixed one-use entry and concrete `PhysicalBackend` methods through a
disposable emulator guest bridge. It exercised program transfer, key presses,
result screenshots, transport events, and RAM cleanup. The guest reported
`GDNEXT 76`, `GDBK12 42`, `NATIVE 42`, and `GDNEXT 77`; only the GD12 256-byte
target changed, and the signed region was unchanged. Reusing its claimed
evidence directory was refused. The armed `COM4` CLI was rejected before any
port access, while the no-port status command returned normally. The guest
bridge models device info, the 13-file export gate, and RAM deletion; it does
not validate physical serial timing, disconnects, or Archive exports.

Before any physical entry is enabled, independently review the controller,
its fixed paths and pinned hashes, the current GD11 recovery certificate,
the physical adapter's RAM cleanup and screenshot timeouts, and the failure
path after a started writer. Obtain fresh calculator `GDNEXT 76`, `GDBK12 42`,
device identity, and 13-export evidence; verify each still matches at the
write boundary. A distinct, explicitly armed physical entry and a plan for
an ambiguous write need separate review. Keep the GD11 certificate and
original ambiguous journal immutable throughout.

The remaining gate is an independent review of the exact pinned controller
and entry files, with fresh **physical** preflight evidence and a recovery
plan for an interrupted writer. Only a separate approval and code change
could enable the physical entry; no hardware GD12 result is claimed here.
