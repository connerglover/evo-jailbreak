# Disabled grouped GD11–GD12 candidate

`tools/run_resident_v7_grouped_physical_candidate.py` is a separate physical
batch design pinned to the independently audited physical GD10 boundary:

| Boundary | Value |
| --- | --- |
| GD10 journal end | `9fc0e45e76f3c465748ed2a638d2c8916133a9e222049edbba07dfc38bee8b11` |
| Read-only status | `GDNEXT 75` |
| Planned blocks | GD11, GD12 |

The physical writer flag is false, and `--port` refuses before transport
creation. The implementation and tests do not access COM4. The disposable
guest path uses the same phase orchestration with actual guest USB transfer,
key, screenshot, and export paths.

The earlier `.build/v7-grouped-physical-candidate-gd08-gd09/summary.json`
replayed GD08 and GD09 from the post-GD07 guest fixture. It reached
`GDNEXT 73` and `GDNEXT 74`, preserved all 13 exports after both blocks,
confirmed all eight full-directory cleanup boundaries, and retained both
one-use intents. Its final guest flash SHA-256 is
`1a40406d687071190d644fe40aced4545f92ed6c51c4bc282d8744721d01bae5`.
The subsequent two-block guest run at
`.build/v7-grouped-physical-candidate-gd09-gd10/summary.json` reached
`GDNEXT 74` and `GDNEXT 75` with 13 matching exports after both blocks, eight
full-directory cleanup boundaries, and separate writer intents. Its final
guest flash SHA-256 was
`6bdabcffd3daa13e096b4e7e71364c3b38e779d15c88ce866f223f69be4b51d9`.
The focused one-block guest control in
`.build/v7-grouped-physical-candidate-gd10/summary.json` reached
`GDNEXT 75` with two 13-record backup gates, 13 matching USB exports, four
full-directory cleanup boundaries, and one retained writer intent. It
preserved the same final flash SHA-256.

For each block, the candidate creates a source-generated `GDBKnn` probe and
a separate `BlockController` journal and one-use writer intent. It requires a
fresh `GDNEXT`, an erased target with the prior block fingerprint, 13 visible
Archive exports immediately before writing, one guarded 256-byte writer,
`NATIVE 42`, the next `GDNEXT`, and 13 exports after writing. Each temporary
Python program may be deleted only if the **entire** directory gained exactly
that RAM program. The full directory must return to its prior state after
deletion. A changed name, an extra entry, a transfer/reset ambiguity, a hash
mismatch, or a failed export stops the batch before the next block.

The outer batch journal records phase and cleanup boundaries. Any existing
batch directory, including an incomplete one, is refused on replay. Recovery
also has a durable one-use claim beside the audited physical journals, so
deleting the batch directory does not unlock the GD10 parent. It is never
automatically removed. Recovery requires manual review of the batch and
per-block journals, one-use intents,
screenshots, current `GDNEXT` and target state, and current 13-variable backup;
the runner never auto-resumes an incomplete batch. The physical path remains
disabled pending independent review and a separately approved activation
change.
Physical RAM pressure during consecutive transfers has not been validated;
an unexpected RAM clear would halt the batch and require manual journal and
device-state review.

```powershell
python tools/run_resident_v7_grouped_physical_candidate.py
python tools/run_resident_v7_grouped_physical_candidate.py --guest-output .build/v7-grouped-example --guest-start 10 --guest-through 10
python tools/validate_resident_v7_grouped_physical_candidate.py --offline-only
# --physical-batch and --port COM4 are disabled before USB access.
```

The current guest fixture starts from the ignored post-GD09 flash at
`.build/v7-grouped-physical-candidate-gd08-gd09/GD09/working.flash`, SHA-256
`1a40406d687071190d644fe40aced4545f92ed6c51c4bc282d8744721d01bae5`.
It is local evidence, not a complete fresh-checkout artifact. Hardware
results and emulator results remain separate.
The candidate has not run GD11 in a guest or on hardware; the current-start
GD11 target remains behind the disabled physical gate.

The focused controls in
`.build/v7-grouped-physical-controls-6nltvirn/summary.json` refused an
altered physical GD10 parent, a physical port, an altered prior writer intent,
a wrong RAM name, an extra directory entry, directory drift after deletion,
and reuse of the parent claim or batch directory. A disposable guest writer
timeout retained the GD10 intent, recorded a halted batch, and did not start
GD11. No control accessed COM4.
