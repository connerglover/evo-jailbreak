# v6 local SDK installer candidate

This is a source-generated, **local** candidate for OS 7.1.0.4421. It adds
per-draw selected/idle icon recoloring to the v5 relocated EVOP runner. The
measured v5 package remains unchanged.

## Rebuild inputs

The builder requires two ignored, user-supplied emulator flash inputs:

| Input | Measured SHA-256 | Local example |
| --- | --- | --- |
| Post-GC 4 KiB GCFIXB source | `1e176a068dbcacd6e1b1117587823f5301b70b671ae38123df328cdac7c6c7eb` | `.build/resident-gc-final-gc-8sz93dfm/working.flash` |
| 12 KiB GCFIXB donor | `27e621f9c9bc13bf1b1ad10242deb49a15fa0a9a0cb182973bbfed93f3df7a73` | `.build/two-stage-gc-restart-ezbusdwh/compacted.flash` |

The donor's 172-byte icon provider must match the checked-in legacy assembly.
The builder changes only those bytes to the new per-draw provider before
regenerating the base and 41 GCFIXD stages. It also checks that GCFIXD and the
four-module GCFIXC follow-up contain the new provider. The generated stage
scripts encode bytes from the owner's OS and measured Archive; they remain in
ignored `.build` and are not committed or published.

```powershell
python tools/rebuild_resident_v6.py --source .build/resident-gc-final-gc-8sz93dfm/working.flash --donor .build/two-stage-gc-restart-ezbusdwh/compacted.flash --output-dir .build/resident-v6-eager-candidate-retryall
python tools/rebuild_resident_v6.py --verify .build/resident-v6-eager-candidate-retryall
```

The checked build has 49 indexed record and stage artifacts. Two independent
builds matched the GCFIXD data/header, GCFIXC data/header, and all 41 stage
program hashes. The second build is under
`.build/resident-v6-eager-candidate-retryall-b/`. All data blocks and the
header tail now finish words containing only intended zero bits. Retirement
also finishes a partially cleared old status byte after checking the old
record with that byte normalized. Stage 49 resumes an
exact one-, two-, or three-byte prefix of the Archive magic word; its script
SHA-256 is `372bf6e5a783a3679b69f9918c296efd7c63644faf1c1f3515055704f3526ad6`.
The GCFIXD data SHA-256 is
`df2cf617ef33ed36441798b5027422dc090c3582a8fdf556f4cda4c9f01ab7cb`;
the eager provider SHA-256 is
`ef2870981d1f0cc5e3cf424c28d31816d64bfb7f5705ae2f5d1f8ab60ed737cb`.
The grouped GCFIXC data SHA-256 is
`d1a4428964db194ace14b734a7013bf5755fdcacb906d594b1c40fc1faf4e48d`.

The disposable guest-install sequence used:

```powershell
python tools/validate_guest_resident_upgrade.py --source-flash .build/resident-gc-final-gc-8sz93dfm/working.flash --stage-dir .build/resident-v6-eager-candidate-retryall/candidate
python tools/validate_guest_resident_bundle.py .build/guest-resident-upgrade-jj4_3oou/working.flash .build/resident-v6-eager-candidate-retryall/candidate/bundle
```

After the two guest emulator installs produce GCFIXD and GCFIXC flash images,
materialize the fixed local stage and wrapper directories, then verify the
offline package:

```powershell
python tools/materialize_resident_v6.py --build-dir .build/resident-v6-eager-candidate-retryall --source-flash .build/resident-gc-final-gc-8sz93dfm/working.flash --installed-d .build/guest-resident-upgrade-jj4_3oou/working.flash --installed-c .build/guest-resident-bundle-lkv9gkad/working.flash
python tools/materialize_resident_v6.py --verify-local
python tools/materialize_resident_v6.py --pack-local .build/evo-sdk-release-v6-candidate.zip
python tools/materialize_resident_v6.py --verify-zip .build/evo-sdk-release-v6-candidate.zip
```

The local ZIP has 61 indexed files and SHA-256
`9bea69ac09b13f122c40c5ec45188eba7cbbd0f693e108bfa923d30f085faafe`.
It supersedes earlier local ZIPs whose data, header, retirement, or magic
stages could not finish some partial words. Those ignored artifacts are saved
locally with `-pre-data-repair` and `-pre-magic-repair` suffixes.
It contains guarded stage scripts, GDNEXT/GCDPOST/GCCPOST read-only probes,
and archived EVSA–EVSD/EVCKPA wrappers. The guarded USB controllers accept
v6 for **offline package verification only**. Their `--probe`, `--install`,
and `--transfer` modes reject v6 before opening a serial port.
`python tools/validate_resident_v6_package.py` checked an extraction in a
different directory, compared the two independent builds, and rejected a ZIP
with one changed stage byte; evidence is
`.build/resident-v6-package-validation.json`.

## Emulator evidence

| Check | Result | Ignored evidence |
| --- | --- | --- |
| 41-stage guest GCFIXD install | Exact record, normal Home and Apps list, signed images unchanged; all retry-safe stages produced the identical final flash | `.build/guest-resident-upgrade-jgpf0kie/summary.json` |
| Guest grouped follow-up | Four modules and checkpoint transferred; GCFIXC active, GCFIXD retired, zero resets | `.build/guest-resident-bundle-lkv9gkad/` |
| OS GarbageCollect | Active records and signed images preserved; Apps list before and after | `.build/resident-gc-final-gc-iuoiwdom/` |
| OS Reset RAM after GC | Runner and SmartPad registered; EvoColor and SmartPad opened | `.build/gc-sdk-reset-rffl0dn2/` |
| Icon focus | 1,080 cyan/blue accent pixels changed and restored; EvoColor opened | `.build/gc-hover-icon-4rzc7ba7/` |
| Read-only probes | GDNEXT distinguished ten stage boundaries; GCDPOST and GCCPOST rejected preinstall/damaged records | `.build/resident-upgrade-status-mg2285g1/`, `.build/resident-bundle-postflight-mfz5wel4/`, `.build/resident-bundle-postflight-qmwe6bwu/` |
| Interrupted commit | Erased, one-, two-, three-byte magic prefixes and both active hooks each survived OS Reset RAM and App opening; the repaired stage 49 completed every prefix; guarded stage 50 retired the old hook from the reset image; an invalid prefix was refused | `.build/resident-v6-commit-window-eloemu1i/summary.json` |
| Data, tail, retirement interruptions | Twelve guest cases passed: byte and word prefixes completed, incompatible words and corrupt replacement refused, partial status retired, complete stages retried without a flash change, cold Home and Apps list passed for each partial write | `.build/resident-v6-stage-interruptions-dj8__m4v/summary.json` |
| Grouped transfer interruptions | Four pauses between completed wrappers and an OS Reset RAM after EVSD resumed to the canonical image; two canceled Kermit transfers left Archive unchanged and full retries matched | `.build/resident-v6-wrapper-resume-t0s_n5fr/summary.json`, `.build/resident-v6-torn-transfer-verified/summary.json` |

An invalid `33ffffff` magic prefix returned `NATIVE 45` and left Archive
unchanged. Repeating stage 49 with the complete magic returned `NATIVE 42`
without changing Archive. Both guest runs are under `.build/v6-commit-window/`.
The full 41-stage guest replay with the repaired stage 49 passed again under
`.build/guest-resident-upgrade-1wkpp905/`. Its final flash SHA-256 is
`a99b5bfb0c9bc8fe219666deac7c0805aceb5dbc34892ca184aa28a6ccb52f98`,
byte-for-byte identical to the earlier guest fixture.
The full replay with retry-safe data, header-tail, magic, and retirement
stages also passed under `.build/guest-resident-upgrade-jgpf0kie/` and produced
that same flash SHA-256.

The completed post-GarbageCollect flash also passed selected, idle, and
reselected icon checks: exactly 1,080 accent pixels changed and returned,
EvoColor opened, and Archive stayed unchanged during the UI run
(`.build/gc-hover-icon-kjecth1p/`).

The grouped v6 fixture also passed two consecutive guest GarbageCollect
cycles with fresh unrelated Archive records retired before each cycle. The
live Apps list opened after both compactions, EvoColor opened, and its 1,080
focus pixels changed from cyan to blue and back in the same RAM session.
There were no guest resets or signed-image changes
(`.build/v6-gc-hover-churn-hgvsr212/summary.json`).

No v6 stage has run on hardware. A fresh read-only device layout and backup
review are required before generating a physical package. This candidate is
bound to the two local flash fixtures and still uses a fixed checkpoint for
the grouped follow-up. A fresh checkout without those user-supplied inputs
cannot rebuild these exact bytes. It is not the one-click, automatic
on-calculator installer.

## Hardware gate

Use the [physical trial review sequence](V6_HARDWARE_TRIAL.md) after the
current-device preflight is available. Hardware modes remain disabled.

The 2026-12-28 physical `GCRES` lines in the research log are historical.
Before enabling any v6 writer, obtain a fresh device OS and Archive check:
the [visible Archive USB preflight](V6_READONLY_PREFLIGHT.md) must export and
match all 13 pinned variables without transferring a calculator program;
the v6 `GDNEXT` must report its exact initial stage after checking the four
OS words, all three App headers, the full active GCFIXB record, the
14-header chain, free address, and erased target. Cross-check it with an
independent read-only `GCRES` run. Export and hash every visible archived
variable again; the prior 13-variable export is not a current backup and
does not include the hidden GCFIXB hook. Record a fresh Archive inventory and
payload-hash baseline as well: `GDNEXT` pins the three App headers, old hook,
chain, and target span, but does not hash every user payload.

The v6 candidate passed the magic commit boundary with all five prefix states,
including the two-active-hook image. Each state cold booted and survived OS
Reset RAM; EvoColor and SmartPad opened. The repaired stage 49 completed each
incomplete prefix and stage 50 retired the old hook from the reset image.
Its data, header-tail, and retirement interruption boundaries now have
focused emulator controls. Completed-wrapper pauses, Reset RAM between
wrappers, and two Kermit callback-boundary cancellations also have emulator
controls. Arbitrary cable loss during flash programming and physical WebTILP
RAM exhaustion remain unverified. Check physical RAM headroom before hardware
use.
Then verify postflight, the live Apps list after GarbageCollect, Reset RAM,
power cycle, and idle-icon stability as separate physical observations.
Keep SmartPad closed while USB is attached. A mismatch or ambiguous stage
result stops installation; it does not authorize repeating a writer.
