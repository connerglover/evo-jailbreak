# GD20 postwrite readback candidate

`tools/run_gd20_postreadback_candidate.py` defines a separate one-use receipt
after the audited GD20 boundary SHA-256
`077118c8cbbc1c948cdc15f4bb594d3632c88f5d6426e0f277375bc6dbbd7fb7`.
Its physical output and lock paths are distinct from GD20's writer entry.
**Physical execution is disabled.** The CLI reports status and rejects a
port argument; it has no physical readback backend.

The disposable guest entry verifies the saved physical boundary and its
independent review pin, rebuilds the source-derived GDBK20 program, checks
device identity, empty Python RAM, and all 13 saved physical-content exports.
It writes a sibling one-use lock and claim before a temporary Python probe is
transferred. It then captures fresh `GDNEXT 85` and `GDBLOCK 44` screenshots,
checks OCR, program hashes, timestamps, ordered transfer/run/capture events,
empty RAM after cleanup, and the 13 exports again. A receipt binds the two
screenshots, event log, claim, lock, and GD20 boundary. Any uncertainty keeps
the lock and claim and blocks automatic replay.

The guest test models identity and exports from saved physical evidence. It
does not read the connected calculator. A physical implementation would need
an independently reviewed read-only USB backend, live 13-variable exports,
and a separate one-use authorization. The current physical calculator may
have advanced beyond `GDNEXT 85`; the guard must refuse if it has. A complete
256-byte block probe does not prove the calculator's full raw Archive header
chain or the later D/E migration.

`python tools/validate_gd20_postreadback_candidate_guest.py` checks a
disposable success, persistent-flash preservation, success replay refusal,
and retained claims after timeout, wrong status, wrong block, and export
drift. It also rejects `--port COM4` and checks that the fixed physical paths
stay unchanged. Evidence: `.build/gd20-postreadback-guest-lgzzrs3j/summary.json`.
This is guest evidence only.
