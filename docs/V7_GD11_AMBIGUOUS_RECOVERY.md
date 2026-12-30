# GD11 ambiguous transfer: offline recovery decision

GD11 is **not confirmed installed**. The physical command stopped while
capturing the selected-program screenshot. The lower USB log has
`before_transfer` for `stage-11-data.py` and no `before_run` for that label.
The controller records `before_run` before sending its Run key, so it did not
send that key in this invocation. The hidden flash target was later measured
by the read-only GD11ST probe. The one-use GD11 writer intent remains; no writer retry or later
physical stage is authorized by this document.

The current physical GD11 journal ends at `block_writer_ambiguous`, hash
`3aeb8ecc6109d721f7c333c707418c5624e14cbf07fe4e64a3607bf664e36826`.
Its file SHA-256 is
`0a2ab22b5258930adc6de8fee9ab3df6684fc6a84930fab658b6dc8ecdafd4fd`.
The one-use intent SHA-256 is
`41a8588bb0ba644b670de2d08107ece160864c35f01533ffee8c6144db779efe`.
It is bound to the audited GD10 parent, v7 package, device identity, and
the packaged GD11 writer. The prior physical checks were `GDNEXT 75`,
`GDBLOCK 42`, and a complete 13-variable backup **before** the ambiguous
transfer. Those checks do not establish the current target state.

## Observation order

1. After reconnect, collect only device info, the full file directory, and
   a screenshot. Save and hash each result. Do not transfer, press keys,
   delete RAM variables, reset, or run GarbageCollect in this first pass.
2. If a `GD11` RAM Python program is present, preserve its listing and export
   before considering any later RAM cleanup. A future target probe needs a
   separately reviewed transfer/run step; the existing program may block it.
3. Only after that review, a source-generated **read-only** target-state probe
   can classify the exact GD11 256-byte target. The target-only `GD11ST`
   candidate reports `GDBLOCK 42` erased, `43` compatible partial, `44`
   exact complete, `46` incompatible, or `47` wrong OS. It never writes flash.
   The generated `GD11ST.py` SHA-256 is
   `bfa05240669307b5d3702fd8abfaa073f23112e0d691cf9503a80f0be5d2313b`.
   [Its separate probe guide](V7_GD11_TARGET_STATE.md) records disposable
   emulator trials for erased, compatible partial, complete, and incompatible
   targets. The physical result is recorded below.
   The existing `GDBK11` also checks the preceding blocks and can return
   `45` for a prefix mismatch before classifying GD11.
4. Pair any target result with a fresh `GDNEXT` and 13-variable export check.
   The v7 `GDNEXT` source checks the App headers, old hook, Archive chain,
   preceding data blocks, and future erased blocks. Exact GD11 completion
   should advance it from `75` to `76`; erased or partial GD11 normally leaves
   it at `75`. Any other result or disagreement stops reconciliation.

The paired `GDNEXT` behavior was checked separately in four disposable guest
flash fixtures. Erased, compatible partial, and incompatible GD11 targets
all returned `75`; an exact complete target returned `76`. Signed and other
persistent flash bytes were unchanged by each read-only run. Evidence is
`.build/v7-GD11-recovery-status-iwyo3r0s/summary.json`. `GDNEXT 75` alone
cannot distinguish erased from partial data. This is emulator evidence; no
COM4 access occurred.

| Target-only probe | GDNEXT | Interpretation | Decision |
| --- | --- | --- | --- |
| `42` erased | `75` | No GD11 target bytes are installed | Preserve intent; do not repeat the ambiguous writer or advance. |
| `44` exact complete | `76` | GD11 target bytes match the pinned package | Candidate for **read-only** reconciliation review; do not replay the writer. |
| `43` or `46` | Any | Partial or incompatible target | Stop; preserve evidence and intent. |
| `47`, or any unexpected code | Any | OS mismatch or unclassified state | Stop. |
| Any code | Mismatched/unexpected | Target and broader layout disagree | Stop; investigate without writes. |

Even the exact-complete branch does not satisfy the current `BlockController`
parent rule. That rule requires a `NATIVE 42` writer-result screenshot and a
normal GD11 postflight, neither of which exists. Advancing would require a
**new, independently reviewed read-only reconciliation certificate** bound
to the original journal and intent hashes, device identity, package, pinned
probe bytes, fresh screenshots, `GDNEXT 76`, and matching 13 exports. A future
controller would need to recognize that certificate explicitly; it must not
forge a normal writer-result event or remove the one-use intent.

An erased target shows that the GD11 bytes are absent, but it does not make
the prior ambiguous command replayable under the current one-use policy.
No automatic recovery writer is defined. The target probe and decision tree
cannot prove unchanged signed-image flash on hardware; emulator preservation
evidence must remain labeled separately.

## Physical passive recovery observation

COM4 later opened without a writer retry. Device info reported the same
product, ID, and OS 7.1.0.4421. The directory contained `GD11` as the only
RAM Python program (`type=15`, size 3,808), alongside the previously visible
archived variables. Two passive screenshots showed the same blank Home
workspace apart from the cursor blink. The `GD11` RAM export was saved at
`.build/usb-control/v7-gd11-passive-recovery-2026-12-30-a/GD11-ram-export.8py2`
(SHA-256 `aa0a873104ab8cc4da01fe8946c79425160cbc54683caa8dd1e42d75f6a4cf04`).
Its embedded source matches the packaged stage-11 source after line-ending
normalization. The passive screenshot, device info, and directory are saved
in the same ignored folder. No key press, RAM deletion, target probe, Reset
RAM, GarbageCollect, or later installer stage was used in this observation.

The exported RAM program was subsequently removed by a separate one-use
RAM-only cleanup. The first cleanup invocation refused before mutation
because a copied hash constant was incomplete; its recovery directory had
not been created. The corrected pinned hash and all seven saved artifact
hashes passed an offline check. The one-use command then printed
`GD11_RAM_CLEANUP_OK`, and a separate directory query showed no RAM Python
program. Its result and before/after directories are in
`.build/usb-control/v7-gd11-ram-cleanup-2026-12-30-a/`. A passive screenshot
afterward matched the earlier blank Home workspace. The original GD11 writer
journal and one-use intent were unchanged. This removes a RAM transfer
artifact; it does not establish whether the GD11 flash target is erased.

## Physical read-only target result

The separately reviewed, one-use `GD11ST` transfer and run returned
`GDBLOCK 42`. The saved screenshot at
`.build/usb-control/v7-gd11-target-recovery-2026-12-30-a/` visibly shows that
line; its SHA-256 is
`49936f9b5ef23d887516aa5614216dc37cf9d1563708bdf605c4ee81bc7d4f57`.
The result record and screenshot hash agree. The generated probe's four OS
word checks passed, and its comparison found all 256 bytes of the GD11 target
erased at probe time. It did not write flash. The original ambiguous journal
and one-use writer intent remain unchanged.

This reading does not establish that the original writer never ran, that other
flash bytes are unchanged, or that the broader v7 stage state is valid. The
probe left `GD11ST` in RAM. Preserve its result, then remove exactly that RAM
program only after confirming it is the sole RAM Python entry. A fresh
`GDNEXT` and matching 13-variable export check are still required before any
new recovery design. The original GD11 writer remains non-replayable.

The one-use exact-name RAM cleanup subsequently printed
`GD11ST_RAM_CLEANUP_OK`. Its before/after full directory check found only the
`GD11ST` RAM entry removed, and its result is saved in
`.build/usb-control/v7-gd11st-ram-cleanup-2026-12-30-a/`. The original
ambiguous writer journal and intent still match their pinned hashes. This is
RAM housekeeping only; it does not advance the v7 installation.

The next one-use read-only `GDNEXT` run printed `GDNEXT 75`. Its saved
screenshot SHA-256 is
`2a4062c43894fc8a206aca432ff8ad02e2df718cc432c01e009713a6b179015a`
in `.build/usb-control/v7-gd11-recovery-gdnext-2026-12-30-a/`. That agrees
with the separate `GDBLOCK 42` reading and the emulator's erased-target
control. `GDNEXT` remains in RAM until an independently checked cleanup.
At that point, the 13 visible Archive exports had not yet been compared.

The subsequent one-use, read-only USB export check compared all 13 visible
Archive variables with their pinned backup lengths, SHA-256 hashes, and Evo
checksums. It printed `GD11_ARCHIVE_BACKUP 13 OK`; its before/after directory
and device identity checks passed. Evidence is saved in
`.build/usb-control/v7-gd11-recovery-archive-2026-12-30-a/`. This confirms
those visible exports at the time of the check, not all hidden flash.

Finally, a separate one-use exact-name RAM cleanup printed
`GDNEXT_RAM_CLEANUP_OK`. Its before/after full directory check found only the
`GDNEXT` RAM program removed; the original ambiguous writer journal and
intent stayed unchanged. The cleanup evidence is saved in
`.build/usb-control/v7-gd11-recovery-gdnext-cleanup-2026-12-30-a/`.

Physical v7 remains at GD11. No replacement flash writer has been built or
authorized, and no later stage, Reset RAM, or GarbageCollect was run during
this recovery sequence.
