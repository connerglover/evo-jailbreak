# EVJRNL2 terminal guest trial

Commit `6e49f01` adds a fixture-bound terminal writer and an emulator trial.
Run `PYTHONPATH=tools python tools/validate_combined_journal_terminal_guest.py`
on Windows with the OS 7.1.0.4421 emulator CLI built. The saved run is
`.build/journal-terminal-6_a27zwm/summary.json` in this workspace.

The guest creates and finalizes an OS-wrapped `EVJRNL2` record. For this
focused trial, the host reconstructs the first 42 combined-hook stage outputs
and journal tokens on a fresh disposable flash copy. The terminal operations
then run as guest Python/native programs:

| Step | Guest result | Persistent effect |
| --- | --- | --- |
| Intent word 0 | `TERM 50` | Exact first four bytes of slot 42 |
| Intent word 1 | `TERM 51` | Exact second four bytes of slot 42 |
| Repeat intent | `TERM 51` | None |
| Activate header | `TERM 42` | Exact four-byte header magic |
| Repeat after activation | `TERM 43` | None |
| Wrong token, journal, or location | `TERM 45`, `TERM 48`, `TERM 46` | None |

The trial cold-boots the complete intent before activation and reaches Home
after activation. All refusal runs report zero guest resets and no persistent
change. The signed-image range is unchanged. Each write is checked for its
exact four-byte target and flash bit monotonicity. Four host builder tests
cover malformed address and geometry constants; run
`python -m unittest discover -s tools -p test_combined_journal_terminal_guest.py`.

An earlier oversized writer reset RAM before any persistent write; its saved
failed trial is `.build/journal-terminal-4rq4jan6/`. The compact writer was
tested on a new copy, not replayed against that stopped flash.

This establishes terminal ordering for the measured emulator fixture. It
does not establish an autonomous calculator installer: a reset after intent
and before magic still needs an independent boot path to find the journal,
verify it, and resume. The first 42 stages in this trial were host
reconstructed, and no physical calculator was used.
