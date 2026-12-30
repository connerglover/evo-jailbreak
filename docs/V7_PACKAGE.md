# V7 resident SDK candidate

V7 is an **offline emulator candidate**. It combines the v6 eager icon provider
with the full module gate in GCFIXD. Its transfer order is `EVCKPA`, `EVSB`,
`EVSC`, `EVSD`, `EVSA`: the checkpoint arrives first, and only the final module
may activate GCFIXC. General installation is still disabled; a stage-zero-only
physical CLI is prepared for a supervised trial.

## Local package

| Artifact | SHA-256 |
| --- | --- |
| `.build/evo-sdk-release-v7-candidate.zip` | `133ed6d6fb484e1e62044b1662f6b8a3ebac475a33e9c2d75e31342adc93a01f` |
| GCFIXD Archive data | `752b7af2d02d7df4ba60b04070634c92f6da36ec543b14cc8cff65e143e8e3ec` |
| GCFIXC Archive data | `d1a4428964db194ace14b734a7013bf5755fdcacb906d594b1c40fc1faf4e48d` |
| Guarded EVSA `.8py2` | `b4ee0ddb5afad2552eedbbb4463304a49b395deb7cd1599e4ad3f77a3bb32c26` |

The earlier full gate experiment targeted a different GCFIXC data image
(`ce06b3d8…`). V7 deliberately targets **the v6 eager icon GCFIXC image**
(`d1a44289…`). `tools/build_resident_v7.py` supplies that v6 bundle to the
full gate builder. The guest activated record was compared byte for byte with
the canonical v6 GCFIXC record; the selected cyan and idle blue icons and the
EvoColor program were then checked on the resulting image.

The ZIP contains 41 guarded stage scripts, five grouped transfer wrappers,
postflight probes, exact manifests, and their source data. `tools/build_resident_v7.py`
generates the stage source from pinned v6 fixtures; `tools/materialize_resident_v7.py`
assembles and checks the local ZIP. These fixture flashes and the ZIP are under
ignored `.build`, so a fresh checkout needs the pinned emulator fixtures or a
future source fixture export. The tracked build and verifier scripts alone do
not regenerate those flash images.

## Rebuild and checks

Run these in `evo-jailbreak`, using the emulator fixtures with the recorded
SHA-256 values. Paths are local and are never sent to hardware.

```powershell
python tools/build_resident_v7.py --v6-build .build/resident-v6-eager-candidate-retryall --source-flash .build/resident-gc-final-gc-8sz93dfm/working.flash --installed-d .build/guest-resident-upgrade-jgpf0kie/working.flash --installed-c .build/guest-resident-bundle-lkv9gkad/working.flash --v6-wrappers .build/resident-bundle-usb-v6 --output-dir .build/resident-v7-source-a
python tools/build_resident_v7.py --verify .build/resident-v7-source-a
python tools/validate_guest_resident_upgrade.py --source-flash .build/resident-gc-final-gc-8sz93dfm/working.flash --stage-dir .build/resident-v7-source-a/candidate
python tools/validate_resident_v7_wrappers.py --build-dir .build/resident-v7-source-a --installed-d .build/guest-resident-upgrade-kaawjczu/working.flash
python tools/validate_resident_v7_one_reset.py
python tools/materialize_resident_v7.py --build-dir .build/resident-v7-source-a --source-flash .build/resident-gc-final-gc-8sz93dfm/working.flash --installed-d .build/guest-resident-upgrade-kaawjczu/working.flash --installed-c .build/resident-v7-wrappers-zttau9r0/working.flash
python tools/materialize_resident_v7.py --pack-local .build/evo-sdk-release-v7-candidate.zip
python tools/validate_resident_v7_package.py
```

The build and pack commands refuse to replace existing outputs. Choose fresh
output names for another run, and inspect the result before removing old
evidence. Two independent v7 source builds produced identical indexes and 56
artifact hashes. Two deterministic ZIP packs produced the same hash. The
package validator extracted the ZIP to another directory, verified its stage
and wrapper manifests there, and rejected a corrupted stage.

## Emulator evidence

| Check | Result | Evidence |
| --- | --- | --- |
| 41 guarded GCFIXD stages | Installed full gate data; signed images unchanged | `.build/guest-resident-upgrade-kaawjczu/summary.json` |
| Five USB wrappers, Reset RAM and Apps list after each | No early activation; final EVSA activated canonical GCFIXC | `.build/resident-v7-wrappers-zttau9r0/summary.json` |
| Five wrappers then one guarded deferred Reset RAM | Native callback activated canonical GCFIXC; damaged EVSA and wrong saved state refused | `.build/resident-v7-one-reset-x9u22gwp/summary.json` |
| Reviewed 14-record source through stage pause/resume and one-reset continuation | 41 stages reached the pinned GCFIXD hash; four guest layout guards and wrong-layout host preflight refused; GCFIXC completed | `.build/resident-v7-end-to-end-hxv2lpp6/summary.json` |
| GarbageCollect | Home, Apps list, active records, signed images preserved | `.build/resident-gc-final-gc-agldw8gg/summary.json` |
| Icon focus after GC | Cyan selected, blue idle, 1,080 changed pixels; EvoColor opens | `.build/gc-hover-icon-s4vxojtv/summary.json` |
| Reset RAM after GC | EvoColor and SmartPad registered and opened | `.build/gc-sdk-reset-lg4boflm/summary.json` |
| ZIP integrity | 63 files, relocation, corruption refusal, v6 baseline unchanged | `.build/resident-v7-package-validation.json` |

All evidence above is from disposable emulator flashes. The physical calculator
has a different, changing Archive layout and has **not** received this package.
The one-reset validator creates an emulator-only `GCRESET.py` and a manifest
bound to the verified v7 records. The USB sender's `--state-in` option keeps
the guest in the post-EVSA state while transferring that Python program; a
fresh boot at that point would run the resident callback before the reset
request. The guarded program calls the OS deferred Reset RAM status writer,
then the resident callback completes at Home. This is a packaged emulator
flow, not a hardware installer or automatic launch of Python after a reset.

`python tools/validate_resident_v7_end_to_end.py` connects the guarded 41-stage
GCFIXD installation to that one-reset continuation from the reviewed 14-record
emulator image. It stops at stage 2, verifies the old hook is active, resumes at
stage 3, and requires the complete GCFIXD flash hash to match the independent
v7 install. It also runs wrong-layout host preflight and four guest refusal
controls. A direct full replay of the corrected command exited successfully,
and `--finalize-from .build/resident-v7-end-to-end-hxv2lpp6` independently
rechecked its saved subprocess summaries without repeating a flash write. The
first trial's host result parser had rejected progress lines before the final
JSON; that parsing issue is fixed and its saved guest results also passed
read-only finalization. These tests exercise host automation in the emulator,
not an autonomous calculator installer.
The current [read-only USB export](HARDWARE.md) matched all 13 visible Archive
variables. The independent [v7 native gate](V7_READONLY_HARDWARE_GATE.md)
verified the hidden hook and erased span on the calculator.
Before any hardware transfer, its current layout, saved user variables, free
span, and active record hashes need fresh read-only preflight checks; each
write stage needs a guarded postflight. Only stage zero has a gated physical
writer path at present.

## Staged USB controller

`python tools/run_resident_v7_usb.py` verifies the local ZIP and files offline.
`--install` stops before a serial port is opened. The two-step Archive-read-only
`--probe` transfers a temporary Python script to RAM. The separate
`--stage-one` path permits only stage zero. The controller
pins the exact v7 ZIP, 41 stage hashes, five wrapper hashes, OS version, and
the SHA-256 of the reviewed device identity. It requires both the independent
`GCRES` clean-layout display and `GDNEXT 64` at the start. It checks identity
again before every writer, journals the result and a `GDNEXT` postflight for
every stage, and verifies each archived wrapper export against its packaged
data in checkpoint-first order. Guest USB normalizes the exported name token;
the controller pins the guest export SHA-256/length and checks its decoded
name, type, flags, version, size, data, and checksum. It also exports and
rehashes all 13 reviewed visible Archive variables before a writer and after
each Archive change.

If a stage outcome is uncertain, the next run may continue only when a fresh
`GDNEXT` probe proves it advanced; the uncertain stage is never retried
automatically. An uncertain wrapper transfer may be skipped only when the
Archive directory contains a complete prefix and its export matches the
package. An absent, changed, or out-of-order record stops the controller.
The wrapper checks cover completed transfers. Calculator Reset RAM and the
final GCFIXC postflight still require a separate supervised boundary; this
controller does not trigger RAM reset. It reports `awaiting_reset_and_gccpost`
after EVSA; only a later explicit `finalize()` with a successful `GCCPOST`
reports completion. A resumed finalization accepts active GCFIXC without
requiring the retired GCFIXD hook to pass `GCDPOST` again.

The journal is bound to the package and reviewed device identity, written with
an integrity chain and flushed for every event. A missing or corrupt journal
cannot resume work. The stage method permits **one stage per supervised
invocation**. A fresh current `GDNEXT` status, stable App/Archive backup, and
poststage status are required around it. Historical RAM clear reports do not
establish a safe free RAM threshold.

`python tools/validate_resident_v7_controller.py` passed offline package,
fake transport, ambiguity, identity drift, and disabled-mode controls. It also
checks the existing disposable guest evidence for the read-only gate, staged
install, five RAM-reset wrapper boundaries, GarbageCollect, Apps list, and
icon focus. Summary: `.build/resident-v7-controller-validation.json`.
`python tools/validate_resident_v7_desktop_guest.py` also drove the concrete
desktop adapter through disposable guest USB and keys: GCRES, GDNEXT 64,
stage zero `NATIVE 42`, GDNEXT 65, GCDPOST, GCCPOST, and an archived EVCKPA
export. A successful USB response that wrote no export file was rejected.
The guest CLI cannot keep its USB session live across separate commands, so
that bridge models only the RAM directory deletion call; it exercises the
adapter's cleanup check. Evidence:
`.build/v7-desktop-guest-x84u3gng/summary.json`.

The physical `GCRES`, packaged v7 `GDNEXT 64`, and 13 visible Archive exports
matched on 2026-12-29 (see [HARDWARE.md](HARDWARE.md)). The probe mode requires
the reviewed device identity and exports again. It runs **GCRES only** on a
new journal directory, leaves the `GCRES` RAM variable for manual removal,
then runs **GDNEXT only** from the same journal after the RAM Python directory
is empty. A changed screenshot, occupied directory, device mismatch, or RAM
clear stops the probe. The owner must manually remove the temporary RAM
variable between phases; the controller does not auto-delete it.

```powershell
python tools/run_resident_v7_usb.py --probe gcres --port COM4 --journal-dir .build/usb-control/v7-probe-new
# After manually removing only GCRES from RAM:
python tools/run_resident_v7_usb.py --probe gdnext --port COM4 --journal-dir .build/usb-control/v7-probe-new
```

The concrete guest test exercised this two-step probe and refused the second
phase while `GCRES` remained in RAM. Both phases also passed on the physical
calculator in the reviewed journal
`.build/usb-control/v7-hardware-probe-2026-12-29-a/v7-probe.jsonl`.

The prepared `--stage-one` path accepts **only that reviewed journal** and
pins its two probe events and screenshot hashes. It has four supervised
invocations: `gcres` confirms the hidden hook
and erased target span, then leaves GCRES in RAM; `preflight` runs a fresh
`GDNEXT 64` and leaves GDNEXT in RAM. `write` requires the GCRES screenshot
from the last ten minutes and the GDNEXT screenshot from the last five,
an empty RAM Python directory, stable identity and all 13 exports, then runs exactly
`GD00`; `postflight` runs `GDNEXT 65` after manual removal of GD00. Each phase
stops with its temporary RAM program in place for manual cleanup. An uncertain
writer result cannot be retried from that journal; a second writer is refused
even after a confirmed result. The CLI uses an exclusive lock, a durable
event journal, a unique screenshot path for every probe invocation, and no
automatic RAM deletion. The guest trial repeated preflight and verified that
its first screenshot remained unchanged.

```powershell
python tools/run_resident_v7_usb.py --stage-one gcres --port COM4 --journal-dir .build/usb-control/v7-hardware-probe-2026-12-29-a
# After manually removing only GCRES from RAM:
python tools/run_resident_v7_usb.py --stage-one preflight --port COM4 --journal-dir .build/usb-control/v7-hardware-probe-2026-12-29-a
# After manually removing only GDNEXT from RAM, and within five minutes:
python tools/run_resident_v7_usb.py --stage-one write --port COM4 --journal-dir .build/usb-control/v7-hardware-probe-2026-12-29-a
# After manually removing only GD00 from RAM:
python tools/run_resident_v7_usb.py --stage-one postflight --port COM4 --journal-dir .build/usb-control/v7-hardware-probe-2026-12-29-a
```

Fake and disposable guest trials passed the four phases, ambiguous-result
refusal, pinned journal, and GDNEXT 65 postflight. **No stage-zero writer has
run on hardware yet.** General installation and later writer stages remain
disabled until supervised validation of the first stage.
