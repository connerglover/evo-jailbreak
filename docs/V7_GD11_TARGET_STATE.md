# GD11 read-only target-state candidate

The physical GD11 attempt ended at a selected-screen timeout before the USB
journal recorded `before_run`. Its one-use writer intent remains present. A
subsequent one-use read-only physical run returned `GDBLOCK 42`; see
[the recovery record](V7_GD11_AMBIGUOUS_RECOVERY.md). No GD11 writer retry
occurred.

`tools/build_resident_v7_gd11_state_probe.py` generates `GD11ST.py` from the
pinned v7 package's exact GD11 256-byte data block. The generated native code
checks four OS words and reads only the GD11 target. It has no preceding-block
gate and no flash-write path. The program prints `GDBLOCK` with these codes:

| Code | Meaning |
| --- | --- |
| 42 | All 256 target bytes erased |
| 43 | Partially written, with remaining desired bits still writable |
| 44 | Exact packaged block complete |
| 46 | Target differs and at least one desired 1 bit has already cleared |
| 47 | OS words differ |

The generated artifact is `.build/v7-gd11-target-state-probe/GD11ST.py` with
SHA-256 `bfa05240669307b5d3702fd8abfaa073f23112e0d691cf9503a80f0be5d2313b`.
The source C SHA-256 is
`509045620f59353de41920163b91ba17198fc2ab46aa3febf2689e7390fb7cb5`.
The manifest SHA-256 is
`948f415bb3279f997baafbf4e6bce7b070f50ee812086ef525c768f300bb227e`.
Regenerate only into a new `.build` directory using
`python tools/build_resident_v7_gd11_state_probe.py <new-directory>`.

`python tools/validate_resident_v7_gd11_state_probe.py` ran erased,
compatible-partial, complete, and incompatible controls in disposable guest
flash. It observed `42`, `43`, `44`, and `46` respectively, with signed and
other persistent flash bytes unchanged in every case. Evidence:
`.build/v7-GD11-state-guest-xnst2a0j/summary.json`. No COM4 or physical
writer was used. The retained physical GD11 journal and intent were not
modified by these tools.
