# Direct TI-84 Evo USB control

The connected TI-84 Evo enumerates on Windows as `USB\VID_0451&PID_E018`,
`COM4`. The [evo_usb_py](https://github.com/Evo-Programming/evo_usb_py)
tool speaks the Evo's serial Kermit protocol and exposes device information,
screenshots, variable transfer, and scancode sending. Its upstream README also
documents these commands. The `ti84evo-emu` repository is separate; no files
there need to change for physical USB access.

## Hardware check and workflow

On 2026-12-28, an ignored local copy of upstream `evo_usb.py` was downloaded
to `.build/usb-control/` at commit
`254f57da6f7bf4b6a9aec977d636561024f493dc` (file SHA-256
`4ba00fb0ca7501ab535b112dfa64f7fd69da1146ebbc9a0b6598fcd63353ac`),
with `pyserial 3.5` in a local virtual environment. Current SDK tools fetch
that exact upstream commit into `.build/usb-control/` if the file is missing,
then verify its SHA-256. They reject a different cached copy. For USB commands,
install `pyserial==3.5` into the Python interpreter running the SDK, or the
local `.build/usb-control/venv`; packaging alone does not need pyserial.
Initially, `--get-info`
returned `Access is denied` because WebTILP held COM4. After WebTILP
disconnected, `--get-info` succeeded and reported OS package `7.1.0.4421`.
Read-only screenshot and directory requests succeeded. The directory request
uses `gotohome=1` and moves the calculator to its Calculator app; it is not a
passive screen query.

With WebTILP disconnected and USB still plugged in:

```powershell
$env:EVO_USB_SERIAL='COM4'
.build/usb-control/venv/Scripts/python.exe .build/usb-control/evo_usb.py --get-info
.build/usb-control/venv/Scripts/python.exe .build/usb-control/evo_usb.py --screenshot .build/usb-control/screen.png
```

The `--key 0x1B` test entered `5` in the Calculator app. Confirmed scancodes
also opened Python File Manager (`PRGM=0x1F`, `Down=0x01`, `Enter=0x09`), ran
the selected Python program (`Y=0x35`), and invoked the Python quit dialog
(`2nd=0x36`, `Mode=0x37`). These values are consistent with the
[TI-84 Evo for PyCharm launcher](https://github.com/Inspyre-Softworks/ti84-evo-for-pycharm/blob/main/src/main/kotlin/com/inspyresoftworks/ti84evo/protocol/EvoPythonLauncher.kt)
and were directly observed in hardware screenshots here. Other key mappings
should be verified before use.

`tools/run_gc_home_fix15_small_usb.py` uses the pinned client bytes and
requires the connected OS version, an otherwise empty RAM Python directory,
the packaged stage SHA-256, a File Manager screen, and the exact `NATIVE 42`
screen crop. It then deletes the temporary RAM stage and records a local
stage journal. It never retries a flash-writing stage automatically. When
the first `GB1D` result screenshot timed out, the runner stopped; a later
read-only screenshot confirmed that stage had completed, so no writer was
repeated. Read-only screenshot retry is now allowed once after a timeout.

The physical GCFIXB continuation completed through `GBH` and read-only
postflight. Screenshots, event-log export, and the stage journal remain under
ignored `.build/usb-control/`. The first Python exit after activation cleared
RAM before the new hook booted. After that boot, the same exit returned to Home
without clearing RAM, and the temporary postflight program remained in RAM.
SmartPad is not opened while USB is connected: the owner reports it cannot
exit until the cable is unplugged.

The owner opened `Mem Management/Delete... > Apps` with physical keys after
remote `2nd`+`Enter` failed to open that menu. A USB screenshot showed the
list open with EvoColor and SmartPad. Before another GarbageCollect, the host
used read-only `--get-file` requests to export all 13 visible archived
variables to `.build/usb-control/pre-gc-backup/`; `sha256.json` records their
sizes and hashes. The hidden GCFIXB record has no normal directory entry and
was verified by GBPOST instead.

After one owner-run OS GarbageCollect, the host fetched the same 13 variables
to `.build/usb-control/post-gc-backup/`. Every exported file and its SHA-256
matched the corresponding pre-GC copy. The OS displayed `GarbageCollect Done`.
`tools/verify_usb_gc_exports.py` independently compared all 13 files
(255,989 exported bytes) and wrote the result to
`.build/usb-control/gc-export-comparison.json`.
The owner then opened the Apps list; a USB screenshot showed EvoColor and
SmartPad there without a RAM clear.
The host sampled EvoColor's unselected icon in 13 screenshots over about
17 seconds: all 13 tile crops matched byte-for-byte. The selected crop used
cyan where the idle crop used muted blue, with 1,080 changed pixels. EvoColor
also opened and exited after GC; SmartPad remained closed with USB connected.
A second idle sample captured six more fifth-row tile crops over roughly
20 seconds after moving Home's selection with the verified USB scancodes
(`Down=0x01`, `Up=0x04`). All six crops matched pixel for pixel; the selected
crop differed in the same 1,080 pixels. These samples did not reproduce the
earlier reported idle flicker.

After that GarbageCollect, the owner ran one OS Reset RAM and reported a
normal return to Home with EvoColor visible. A USB screenshot at
`.build/usb-control/post-gc-reset-home.png` confirmed the fifth-row custom
tile. The device directory still listed the 13 visible archived variables;
read-only re-exports to `.build/usb-control/post-gc-reset-backup/` matched
their post-GC copies byte for byte (255,989 bytes). The comparison is in
`.build/usb-control/post-gc-reset-comparison.json`. The hidden boot hook was
not directly exported, and SmartPad was not opened. The directory query moved
the display to Calculator.

The owner then unplugged USB and power-cycled normally. EvoColor remained
visible, confirmed by `.build/usb-control/post-gc-powercycle-home.png` after
USB was reconnected. SmartPad remained closed throughout these USB checks.

## Guarded GCFIXD controller prototype

`tools/run_resident_distinct_usb.py` verifies the measured 41-stage package
without touching the calculator when run without arguments. Its explicit
`--probe` mode transfers `GDNEXT` to temporary RAM, runs the Archive-read-only
check, reports the next stage, and stops before any installer stage. Its explicit
`--install` mode uses the same reviewed serial client and checks the read-only
`GDNEXT` result before every writer. It does not retry an ambiguous writer.
The completed-run `GCDPOST` text is also checked before reporting success.
The controller defaults to the v4 package, which retains v3's exact-partial
first-word resume guard and adds the menu-preferring program runner. The v3
first-two-stage emulator sequence passed; no GCFIXD writer has run on hardware.
The full 41-stage v3 emulator install also passed
cold Home, the Apps list, and signed-image checks. The serial port vanished
during a read-only preflight, so a live `GDNEXT` check remains pending until
USB is stable.

The newer v7 controller has now passed both automated read-only phases on
COM4: `GCRES` matched the active hook, three App headers, and erased target;
after removing that temporary RAM program, `GDNEXT` returned `64`. Both
phases re-exported the 13 visible archived variables. The journal and exact
results are recorded in [HARDWARE.md](HARDWARE.md). This does not enable
`tools/run_resident_v7_usb.py --install`; its flash writer remains disabled.

`tools/package_evo_sdk_release.py` now collects the exact v4 stage scripts,
wrappers, probes, manifests, and three pinned screen references into a local
`.build/evo-sdk-release-v4.zip`. Its SHA-256 is
`22526e386b6087b598121fd49b0b5a3b5e25f5a5491c11fcd52674ee365cefa7`.
A second build produced identical bytes. An isolated extraction passed both
offline package validators; a damaged stage and a changed screen reference
were rejected before USB access. This bundle is for a local checkout and
contains no OS image, flash fixture, or user backup.
The stage and bundle controllers now resolve their probes, 41 stage scripts,
and five Archive wrappers from the selected package directories. A copied
package pair passed offline checks with `--stages` and `--bundle`; four unsafe
manifest paths, a modified stage, and a modified wrapper were rejected
(`tools/validate_resident_package_path.py`,
`.build/resident-package-path-fu37dkdm/`). The pinned hardware screenshot
references still come from the checkout. The combined installer also compares
the selected stage image hashes to the bundle's expected source image before
USB access. No USB installation was tried.

`tools/package_resident_bundle_transfer.py` now packages the four `EVS` modules
and the `EVCKPA` checkpoint as type-15 USB Archive wrappers. It verifies the
source hashes, pinned USB encoder, and the exact records produced by the guest
emulator before writing an offline manifest. The checkpoint is last because
its activation can trigger the resident Home callback. These wrappers have
not been transferred to hardware; the current hardware hook is still GCFIXB.
`tools/validate_resident_bundle_wrappers.py` sent those five wrappers through
the guest's native-file USB path on disposable flash. Each resulting Archive
record matched its packaged data and header hash. Cold Home committed GCFIXC
with no reset or signed-image change. The final flash SHA-256
`8205f33b1b1e3b3422cd594b21b6509118ffdfbd767259fa8ab49e7a1ef44dc4`
is byte-identical to the raw-source guest transfer control under
`.build/guest-resident-bundle-zjxtebrv/`, which subsequently passed
GarbageCollect and Reset RAM. This proves emulator wrapper behavior, not
physical USB transfer behavior.
`tools/run_resident_bundle_usb.py` now checks this package offline by default.
Its explicit `--transfer` path requires `GDNEXT 128` on a fresh start and the
GCFIXD postflight screen before a partial transfer, checks existing
module/checkpoint names, transfers missing modules
before the checkpoint, and exports each variable to compare its source bytes.
Afterward it runs the exact-layout, Archive-read-only `GCCPOST` probe and
requires `NATIVE 42` before reporting GCFIXC committed. In disposable emulator
controls the probe printed `NATIVE 42` for the completed bundle and `NATIVE 45`
before installation or when one GCFIXC data byte was damaged, with no Archive
or signed-image change (`.build/resident-bundle-postflight-9hioxsod/`). It journals every transfer
and stops after any uncertain result without
retrying. This path has not run on the physical calculator.
On a later run it now accepts only a contiguous `EVSA`–`EVSD` prefix, exports
each existing module to check its source before sending the first missing one,
and keeps `EVCKPA` last. If the checkpoint is already present, it only runs
the GCFIXC postflight. Offline controls rejected out-of-order or duplicate
module listings before any write, resumed a verified two-module prefix at
`EVSC` without resending `EVSA` or `EVSB`, and verified the completed path
without resending a variable. Live
USB interruption recovery remains unverified.
An emulator USB trial also stopped after transferring `EVSA` and `EVSB`, cold
booted with GCFIXD still active, then transferred `EVSC`, `EVSD`, and `EVCKPA`.
The resulting Archive and signed-image bytes matched the uninterrupted
wrapper-transfer control exactly (`.build/resident-bundle-resume-rrvwog13/`).
The extra cold boot changed OS state outside those regions. This validates a
module-boundary interruption in the emulator, not an interrupted in-flight
flash write or physical USB recovery.
`tools/install_evo_sdk_usb.py` now combines the guarded GCFIXD stages and
archived bundle under one explicit `--install` command. It checks both packages
offline by default. On a fresh device layout it runs the stages then bundle;
if module or checkpoint names are already present it routes to the bundle's
verification and resume path. Offline route controls covered fresh, partial,
and checkpoint-present states. It has not run on hardware and still leaves the
OS Reset RAM check as a separate final validation step.
The offline package check and a two-stage emulator USB sequence passed; the
physical `--install` mode has not run. If COM4 or the Home screen differs, it
stops and preserves screenshots and a JSONL journal under `.build/usb-control/`.
It does not open SmartPad while USB is connected.

The default offline package is now v4. It includes the runner's `EVOMENU`
preference, so a later program transfer no longer displaces the menu. Its
41-stage GCFIXD install passed cold Home and Apps-list checks
(`.build/guest-resident-upgrade-lipt786_/summary.json`); the archived GCFIXC
bundle committed on guest boot (`.build/guest-resident-bundle-vrekj17a/`).
All five exact `.8py2` wrappers transferred through guest USB
(`.build/resident-bundle-wrappers-oev_7pl7/`). The v4 next-stage probe passed
ten boundary and damage controls (`.build/resident-upgrade-status-etpfzceo/`).
Stopping the v4 wrapper transfer after `EVSB`, cold booting, and sending the
remaining wrappers produced Archive and signed bytes identical to the
uninterrupted transfer (`.build/resident-bundle-resume-215muaog/`).
Compact read-only GCFIXD and GCFIXC postflights distinguished installed from
preinstall and damaged records without changing Archive. The installed menu
opened both programs after GarbageCollect and rejected a corrupt carrier
(`.build/evop-menu-zpsc91kr/summary.json`). These are emulator results; the
v4 package has not been sent to the calculator.
