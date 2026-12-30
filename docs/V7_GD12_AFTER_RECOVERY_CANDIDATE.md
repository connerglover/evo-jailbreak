# GD12 after the distinct GD11 recovery

Status: **armed for one supervised physical entry; GD12 has not been run on
the calculator**. `tools/run_gd12_from_recovery_candidate.py` and
`tools/run_gd12_recovery_usb_entry.py` each have a physical flag enabled.
The entry requires its exact controller/validator SHA-256 pins, arm token,
COM4, and unused fixed evidence paths. Running either file without arguments
only prints read-only status and opens no port.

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
evidence directory was refused. After the flags were enabled, the no-port
status command returned normally, and wrong token or port arguments were
rejected before any port access. The guest
bridge models device info, the 13-file export gate, and RAM deletion; it does
not validate physical serial timing, disconnects, or Archive exports.

Before the supervised entry, recheck the exact pinned files and current GD11
recovery certificate. The entry obtains fresh physical `GDNEXT 76`,
`GDBK12 42`, device identity, and 13-export evidence, and checks them again
at the write boundary. Keep the GD11 certificate and original ambiguous
journal immutable throughout.

## Ambiguous writer: stop and reconcile

If the command times out, disconnects, resets, shows no `NATIVE 42`, or
halts after `GD12` transfer or `before_run`, **do not retry the writer or
delete its claim, marker, evidence directory, or transport events**. A
started write is ambiguous even if no result screenshot was saved. Preserve
the computer's GD12 claim and all screenshots, exports, and event logs as
well as the original GD11 journal and recovery certificate.

First passively replug USB and capture device info and the directory without
running a program. Inspect whether `GD12` remains in RAM. In a separately
reviewed read-only session, run `GDNEXT` and `GDBK12`, with screenshots and
hashes, to distinguish `GDNEXT 76/77` and erased (`42`), compatible partial
(`43`), or complete (`44`) GD12 target. Re-export and compare all 13 visible
Archive variables. Save the read-only results in a new evidence directory;
never rewrite the original one-use journal to make an ambiguous write look
complete. Only after those results and a fresh RAM directory check may a
separately reviewed cleanup remove the named RAM probe or writer, with the
full directory checked again afterward. Avoid Reset RAM and GarbageCollect
during reconciliation. Any further write requires a distinct recovery design
and review; this entry's writer intent is never reused.

The remaining gate for the owner is a single supervised hardware attempt
and its captured postflight. Emulator and fake results do not establish
physical USB timing, disconnect behavior, or Archive exports.
