# V7 GD01 continuation candidate

`GD00` is the only v7 writer run on the physical calculator. Its physical
postflight was `GDNEXT 65`. The next stage passed offline validation and an
independent review of its read-only target gate and replay controls. The
supervised GD01 path is enabled, but has not run on physical hardware.

The stage-one command is separate from the stage-zero CLI. It binds to the
exact 14-event physical GD00 journal chain ending in
`c10943ccf437735dce683d1b767f135758b64fd7f827556f185dc3db0d580e2d`
and rehashes the saved GCRES, preflight, writer, and postflight screenshots.
It uses a new durable `v7-stage1.jsonl` journal, leaving `v7-probe.jsonl`
unchanged. It checks the OS/device identity, all 13 visible archived exports,
and an empty RAM Python directory before each phase.

The planned supervised phases are:

1. Run packaged read-only `GDNEXT` and require `65`. Remove that temporary
   RAM Python program manually.
2. Within five minutes, run **only** packaged `GD01`, SHA-256
   `dfb93f5804c327e38529ed011eb742b4b5db5aee8171dc002071c3b88fcf7817`.
   Record the writer start before transfer, require a captured `NATIVE 42`,
   and stop. Remove only `GD01` from RAM manually.
3. Run packaged read-only `GDNEXT` and require `66`. Recheck the 13 visible
   exports. Remove the temporary status program manually after review.

Each phase has its own screenshot file and SHA-256 entry. A writer start with
an uncertain result blocks retry. The generated `GD01` native program guards
the exact prior block and rejects a current block whose bits cannot be
repaired. `GDNEXT 65` alone does not prove the next block is erased, so a
writer rejection must be treated as a stop, never as permission to retry.

## Emulator evidence

`python tools/validate_resident_v7_stage1_usb.py` used the concrete desktop
adapter with a disposable guest flash containing only the verified GD00
block. It observed `GDNEXT 65`, `GD01` `NATIVE 42`, then `GDNEXT 66`.
The new block at `0x00fbd9e8` matched SHA-256
`78f6a034d4c87a2203494c739b7e8488774d8fba79d373c654dd372332947b45`.
Signed images and all other persistent flash bytes matched the input fixture.
An incompatible occupied byte in the GD01 block produced a guarded refusal
without a persistent flash change. Fake transport cases refused wrong identity,
changed backup, busy RAM, wrong status, tampered screenshot, and ambiguous
writer retry. The public CLI refused the physical `--phase write --port COM4`
invocation before creating a USB adapter.

The last passing disposable guest evidence is in ignored
`.build/v7-stage1-guest-vk7lkftm/summary.json`. The guest bridge models the
operator's RAM deletion between invocations; it does not prove that physical
RAM cleanup or GD01 transfer will succeed. No COM4 access occurred in this
stage-one validation.
