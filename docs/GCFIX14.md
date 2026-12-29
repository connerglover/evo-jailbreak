# GCFIXA replacement trial

## GCFIXB follow-up: Python exit after GC

Hardware GCFIXA passed one GarbageCollect and both Apps still opened, but
`Mem Management/Delete... > Apps` cleared RAM afterward. Later, the owner
reported both extra tiles missing after leaving Python with `2nd` + `mode`.
The old `ArchiveLayout.py` returned `ARCHIVE 42 5 12 16522036`, because it
stops at retired GCBOOT; that output does not show the active replacement.
Hardware `GBSPAN.py` returned `ARCHCHAIN 42 0 15 14 16513212` twice,
including after an unexpected RAM clear on ordinary power off/on. `GBOLD.py`
returned `GBOLD 42 0x13123db4`. The owner then ran only `GB0.py`, which
returned `NATIVE 42`. Opening `GB1.py` in Python then cleared RAM before any
`NATIVE` line. EvoColor and SmartPad were still present. The read-only
`GBSTAT.py` printed `GBSTAGE 42 1 0 0 0 0` and
`GBSTATUS 255 255 255`: GB0 is complete, GB1's block is erased, and the old
hook remained active. The cause of the GB1 RAM clear is still unknown. The new
GCFIXB header was subsequently activated through the shorter continuation.

The shorter continuation package in `deliver/GcHomeFix15Small/` replaces GB1,
GB2, and GB3 with twelve guarded 256-byte writes named `GB1A` through
`GB3D`. It required GB0 complete and the remaining target erased, matching
the reported hardware `GBSTAT` result. Each stage checks the previous data
prefix and the old record before writing. `GB1A.py` is 4,134 bytes, down from
7,206 bytes for `GB1.py`. This may reduce Python RAM pressure, but the cause
of the earlier GB1 clear is not established. The package is an alternative
continuation, not an additional copy
of the GCFIXB Archive record.

In the emulator, `tools/validate_gc_home_fix15_small.py` guest-ran all twelve
short writes plus the original `GBR`, `GBT`, and `GBH`. The first 1,024 bytes
were host-seeded to represent the already-tested GB0 result. Every guest stage
returned the expected success screen with zero resets and only in-range flash
changes; the final Archive matched the original guest-installed GCFIXB byte
for byte, and EvoColor opened after cold boot
(`.build/gc-home-fix15-small-test-d5z6a91f/`). Out-of-order GB1B, an occupied
GB1A target, and a modified old record each refused to change flash or reset
(`.build/gc-home-fix15-small-guards-xeepu7zt/`). This is emulator evidence.

### Physical continuation on OS 7.1.0.4421

After WebTILP released COM4, the host queried device information, captured
screenshots, transferred RAM Python files, and sent calculator scancodes
through `.build/usb-control/evo_usb.py`. The hardware `GBSTAT` first repeated
`GBSTAGE 42 1 0 0 0 0` and `GBSTATUS 255 255 255`.
`GB1A` through `GB3D` each produced a `NATIVE 42` screenshot. The USB runner
deleted each temporary RAM program after success. The first `GB1D` result
screenshot timed out, so the runner stopped; after serial reconnection, a
fresh read-only screenshot showed `NATIVE 42`. `GB1D` was not rerun.
Read-only `GBSTAT` then returned `GBSTAGE 42 1 1 1 1 0` and
`GBSTATUS 255 255 255`, confirming all four data blocks matched the packaged
fingerprints while the old record remained active.

`GBR`, `GBT`, and `GBH` each returned `NATIVE 42`. `GBPOST` then printed
`GBPOST 42 OK 0x3b3f6da3 0 255`, confirming the active replacement record
and retired old record. The first Python quit immediately after activation
displayed `RAM Cleared`. The new Archive hook had not yet been loaded into
live RAM, so this did not test GCFIXB's boot behavior. The calculator returned
to Home; EvoColor was visible and opened its blue-plus screen. SmartPad was
not opened with USB connected, per the owner's instruction.

After that RAM clear and boot, read-only `GBPOST` again printed the expected
line. Quitting Python through `2nd`, `Mode`, confirmation, and `Enter` returned
to Home without a RAM clear. The RAM `GBPOST` program remained listed,
independently confirming that RAM was retained. The temporary program was
then deleted. `Mem Management/Delete... > Apps` opened normally before a new
GarbageCollect and listed EvoColor and SmartPad. The owner ran one OS Catalog
GarbageCollect with USB connected; it finished normally and a USB screenshot
showed `GarbageCollect Done`. All 13 visible archived variables re-exported
afterward were byte-for-byte identical to their pre-GC files, as recorded by
matching `sha256.json` manifests. The owner then opened
`Mem Management/Delete... > Apps` again. A USB screenshot showed the list
without a RAM clear, with EvoColor and SmartPad present. This is the first
physical pass for the earlier post-GC Apps-list failure. A subsequent OS
Reset RAM returned to Home with EvoColor visible; USB re-export of all 13
visible archived variables matched the post-GC copies byte for byte. A
normal power-cycle then kept EvoColor visible, confirmed by a USB screenshot.
The owner separately reported EvoColor still visible after a normal off/on
following the post-GC Reset RAM check; USB was reconnected afterward.
After GC, EvoColor opened to
its blue-plus screen and exited with `Y=`. Thirteen idle Home screenshots over
about 17 seconds had identical EvoColor icon pixels. The selected icon used a
cyan outer diamond and the idle icon used muted blue, differing in 1,080
pixels; no flicker was captured in that sampling window. Hardware screenshots
and the USB stage journal are in ignored `.build/usb-control/`.

The physical-order GCFIXA emulator fixture reproduced tile loss after the
same Python exit: Home rebuilt 15 entries instead of 17 and cleared the
SmartPad RAM image. The replacement `GCFIXB` adds a guarded count-15 refresh
that restores SmartPad, Help, and EvoColor from the active Archive record.
`tools/build_gc_home_fix15.py` makes seven guarded stages for the exact
physical-order GCFIXA fixture. The boot hook now bounds its saved Archive
pointer before reading it. Guest installation of that build completed all
seven stages without reset under `.build/gc-fix14-tcng4mv1/`. The installed image
survived `2nd` + `mode` after `ArchiveLayout.py`; both Apps opened and the
Home registry matched cold boot (`.build/gc-fix-layout14-ycki3edp/`). Guest
GarbageCollect preserved 14 active records, the lower AppVar, and signed
images; the Apps list opened live and after cold boot
(`.build/gc-fix-physical-gc-igj4u4c8/`). The guarded build also kept both Apps
after the same Python exit following GC (`.build/gc-fix-layout14-0b5trkx0/`).
These results use a
disposable emulator flash copy, not a hardware install.
Six stale-layout and out-of-order stage controls stopped without flash changes
or guest resets (`.build/gc-fix14-guards-pdeine7k/`). Fifteen post-GC idle
samples showed the muted blue icon state with no guest resets
(`.build/gc-live-hover-nkanlyhm/`).

The reviewable package is `deliver/GcHomeFix15/manifest.json`. Its seven
stages have byte-for-byte matching SHA-256 values to the guest-installed
candidate. Before `GB0.py` on hardware, run only its read-only probes:

| Program | Required output | Check |
| --- | --- | --- |
| `GBSPAN.py` | `ARCHCHAIN 42 0 15 14 16513212` | Full Archive chain and erased 4,140-byte target. |
| `GBOLD.py` | `GBOLD 42 0x13123db4` | Entire active GCFIXA record. |

Stop if either line differs or a transfer clears RAM. GB0 ran on hardware;
GB1 cleared RAM before producing a result and did not write its block. The
packaged `GBPOST.py` should print
`GBPOST 42 OK 0x3b3f6da3 0 255` only after all seven stages finish. Six
read-only emulator controls covered ready, occupied, retired, installed, and
preinstall states without reset or flash changes
(`.build/gc-home-fix15-probes-fnfc89ly/`). This package is specific to the
reported physical-order Archive layout and OS 7.1.0.4421.
The optional read-only `GBSTAT.py` prints `GBSTAGE` and `GBSTATUS`. Emulator
controls gave `GBSTAGE 42 1 0 0 0 0` after GB0, `42 1 2 0 0 0` for a partial
GB1 block, and `42 1 1 0 0 0` when GB1 was complete, without reset or flash
change (`.build/gc-home-fix15-status-2cy1qthr/`).

The original GCFIXA trial targeted one TI-84 Evo on OS 7.1.0.4421 with the
post-GC layout `ARCHIVE 42 0 14 16517352`. At that stage the calculator ran
the older GCBOOT. Its Apps list cleared RAM after GarbageCollect, and its
idle custom icon flickered. EvoColor and SmartPad still opened after that
automatic RAM clear.

## Old-order package (blocked on hardware)

Run these before any installer stage:

| Program | Required output | Purpose |
| --- | --- | --- |
| `deliver/ArchiveGcSdkSpan4140.py` | `ARCHIVE 42 0 14 16517352` | Checks the entire replacement span is erased. |
| `deliver/GcFixRecord14.py` | `GCOLD 42 0xbc55a030` | Checks the relocated old GCBOOT record. |

Stop if either line differs. The seven installer stages also check the
required record fingerprints before writing. **The physical old-record probe
returned `GCOLD 42 0xc531fdea`, so the present package is stopped. Do not run
any `GF` stage until the mismatch is explained and the package is rebuilt.**

The follow-up physical `GcFixBase14.py` returned
`GCBASE 42 0x287823ea 0x47ced16d`, while the reconstructed emulator record
returned `GCBASE 42 0x352395f6 0x666d743f`. Both data and header differ.
`GcFixHeader14.py` then showed that `0x00fc1914` is not an Archive header on
the calculator: `GCIDENT` began with `0xe7833001` instead of `0x23455432`.
Thus the physical 14-record order differs from the reconstructed fixture.
`GcFind14.py` is a bounded read-only header-chain scan for the active GCBOOT.
Its emulator control found the reconstructed header at `16521492`, length
`4096`, status `255`, with free address `16517352`; it made no guest reset or
signed-image/Archive change. The physical scan returned
`GCFIND 42 14 16522036 4096` and `GCSTATE 255 16517352`. This is a 544-byte
shift from the reconstructed header. Moving one complete 544-byte AppVar
record below GCBOOT in a disposable emulator copy reproduced the six physical
header-probe words and the `0x47ced16d` 44-byte fingerprint at the old probe
address. Its lower 4,096-byte fingerprint did not match physical hardware,
so the copy is a layout hypothesis, not an exact physical flash image.
The physical `GcActual14.py` returned `GCACTUAL 42 0x352395f6 0x666d743f`,
matching the reordered emulator copy's active GCBOOT data and header. The
wrong-order control returned `GCACTUAL 46 0x0 0x0`; both emulator probes
preserved Archive and signed images. This confirms GCBOOT's content at the
discovered address, but not every neighboring record. `GcMap14.py` reads the
other App headers and the lower AppVar header before a replacement is built.
**All existing `GF` stages remain stopped; they target the old order.**

On hardware, running `GcMap14.py` cleared RAM before it printed any lines.
The calculator returned to Home with EvoColor and SmartPad still visible.
The cause is not identified; emulator trials of this read-only probe had zero
resets. Do not rerun it on hardware. Its missing map output does not establish
the neighboring header fingerprints. No replacement installer has run.

## Physical-order candidate

`deliver/GcFixPhysical14/manifest.json` is a separate seven-stage package for
the discovered GCBOOT header at `0x00fc1b34`. Its `PF0`-`PFH` stages guard the
erased target, the exact old GCBOOT record, and three upstream App headers.
They do not compare the lower 500-byte AppVar data with the reconstructed
fixture. The old `deliver/GcFix14/GF*.py` package remains invalid on hardware.

Guest Python installed all seven physical-order stages in the reordered
emulator fixture without a reset. A variant with changed lower AppVar data
also installed, left that entire record unchanged, and opened the Apps list.
Guest GarbageCollect on that variant preserved all 14 active records and
signed images; cold boot, EvoColor, SmartPad, and the Apps list worked
afterward. Selected cyan and idle muted-blue icon pixels were stable through
nine 100-500 ms redraw samples after GC. Evidence is in ignored
`.build/gc-fix14-uqjlj2ul/`, `.build/gc-fix14-q4ma8xm4/`,
`.build/gc-fix-physical-gc-524rmt1r/`, and `.build/gc-live-hover-7tgim6l2/`.
Eight invalid-order/partial-state controls refused without changing flash.

The calculator's fresh erased-span check again returned
`ARCHIVE 42 0 14 16517352`. Hardware `PF0.py` printed `NATIVE 42`, and a
follow-up `GcActual14.py` still printed the matching
`GCACTUAL 42 0x352395f6 0x666d743f`. The owner also noticed EvoColor and
SmartPad absent around an accidental off/on during this step; the exact
sequence and current Home state are being checked. **PF1 and later stages are
stopped until the missing tiles are explained.** In an independent emulator
trial, cold boot immediately after guest PF0 had zero resets, Home, and the
EvoColor launcher pointer `0x20140600`.
The physical `APPSTATE.py` read both RAM launcher pointers
(`0x20140600`, `0x20150040`) and RAM VTOR, but Home source count was `15`
instead of the earlier physical `17`. Both tiles were absent on Home.
Exiting Python with `2nd` + `quit` then cleared RAM; Home returned normally
and both tiles reappeared. On the emulator PF0 fixture, cold boot and
`APPSTATE.py` returned Home source count `17` with both launchers active.
Emulator `2nd` + `mode`, then confirmation, exited Python to Home with zero
resets. The temporary physical Home count of 15 and the exit reset are not
reproduced by that fixture. PF1 and later stages were held pending a
read-only check of PF0's staged bytes.
The small physical read-only `Pf0Status14.py` then printed
`PFZERO 42 1 255`, confirming PF0's complete block and active old GCBOOT.
Emulator before/after controls printed `PFZERO 42 0 255` and
`PFZERO 42 1 255` with no flash change or reset. PF1 is the next bounded
stage; no later stage has run on hardware.
Hardware `PF1.py` then printed `NATIVE 42`; the first two bounded data
blocks passed their staged writer checks.
Hardware PF2 returned `NATIVE 42`. The old GCBOOT remains
the active boot hook through these data stages.
Running hardware PF3 cleared RAM before any `NATIVE` line. EvoColor and
SmartPad still appeared and opened after that clear. `Pf3Status14.py` is a
compact read-only fingerprint of just that
1,024-byte block and the old GCBOOT status. Its emulator erased/complete
controls printed `PFTHREE 42 0 255` and `PFTHREE 42 1 255` with zero resets
and unchanged flash.
Physical `Pf3Status14.py` returned `PFTHREE 42 0 255`: the fourth block
remained erased and old GCBOOT active. PF3's RAM clear occurred before any
flash write to that block. One retry after the RAM clear returned `NATIVE 42`,
verifying the fourth block. PFR is the next stage; it verifies all 4,096
data bytes before retiring the old boot record.
Hardware PFR returned `NATIVE 42`, confirming the full staged data and the
old record before changing its active status from 255 to 0. The new record
does not yet have an active header; PFT is next. Avoid power off, Reset RAM,
or GarbageCollect until PFH activates the replacement.
Hardware PFT returned `NATIVE 42`, leaving only the new header's four-byte
magic erased. PFH is the final activation stage; postflight must follow before
any reset or GarbageCollect.
Hardware PFH returned `NATIVE 42`, writing the final four-byte `2TE#` magic.
The replacement record is now active in Archive, pending the read-only
physical-order postflight fingerprint and status check.
The physical postflight printed `GCFIX 42 OK 0x13123db4 0 255`, matching the
entire installed GCFIXA record and both expected status bytes. The physical
`ArchiveLayout.py` then printed `ARCHIVE 42 5 12 16522036`. This is the
expected refusal at the retired old GCBOOT header: an emulator run on the
complete physical-order replacement printed the exact same line, with zero
resets and unchanged flash. The initial `ARCHIVE 42 0 15 16513212` expectation
was wrong because this older diagnostic stops at any retired header. The owner
reported another RAM clear while quitting Python; Home and App behavior after
that clear are pending. Apps-list and hardware GC tests remain pending.
On the installed physical-order emulator fixture, the same `ArchiveLayout.py`
result followed by Python's quit confirmation returned to Home with zero guest
resets and no flash changes. This does not reproduce the hardware RAM clear;
the physical cause remains unknown.
The physical-order emulator fixture also completed guest GarbageCollect, then
returned to Home and opened `Mem Management/Delete... > Apps` in the same live
RAM session without a reset. All 14 active records and both signed images
matched before and after compaction. A separate cold boot opened both Apps and
the Apps list. The exact live Home/flash snapshot is saved under
`.build/gc-fix-physical-gc-6hpmyzwi/`; 15 idle-icon samples at 10–500 ms
all read muted blue `RGB(0,105,214)` with zero guest resets under
`.build/gc-live-hover-6ipx3eg9/`. Hardware post-install GC remains untested.
A new bounded read-only `GcFixFind14.py` follows retired records and finds the
active GCFIXA. Its emulator control printed
`GCFIXFIND 42 15 16517352 4096` / `GCFIXSTATE 255 16513212` before GC and
`GCFIXFIND 42 14 16521492 4096` / `GCFIXSTATE 255 16517352` after GC,
with no reset or flash change. It has not run on hardware.

The RAM clear from the read-only map probe is unexplained, so a hardware
stage needs a fresh erased-span check and a status check before the next one.
The physical-order postflight is
`deliver/GcFixPhysicalPostflight14.py`; its emulator installed control printed
`GCFIX 42 OK 0x13123db4 0 255`, while the preinstall control mismatched.
Both left flash unchanged.
An optional read-only `GcFixPhysicalStageStatus14.py` probe distinguished
initial, retired, header-tail, and final states in four emulator controls
without changing flash. It is for diagnosing an interrupted stage; `NATIVE 42`
from each guarded writer already requires an exact readback of that stage.

## Old-order stage sequence (emulator reference only)

The package is `deliver/GcFix14/manifest.json`. Run one stage, check its
`NATIVE 42` output, then proceed to the next:

1. `GF0.py` through `GF3.py`: four guarded 1,024-byte data blocks.
2. `GFR.py`: retire the old GCBOOT status byte.
3. `GFT.py`: write the new header fields while its magic remains erased.
4. `GFH.py`: write the four-byte `2TE#` magic to activate GCFIXA.

If RAM clears after `GFR.py` or `GFT.py`, the emulator returns to stock Home
until `GFH.py` completes. Stop and report the screen before taking another
step. Do not run GarbageCollect or Reset RAM during the staged installation.

After `GFH.py`, the read-only `deliver/GcFixPostflight14.py` should print
`GCFIX 42 OK 0x13123db4 0 255`. This old-order package is retained as an
emulator reference. The physical-order GCFIXA replacement and later GCFIXB
continuation are described above.

## Emulator evidence

The seven stages were transferred and run through guest Python on the
reconstructed post-GC Archive. Both intermediate states booted, and the
final build booted EvoColor and opened the Apps list. Two further guest GC
cycles preserved active records and signed images; the Apps list opened in
each live post-GC RAM session. Nine idle-icon samples from 100 to 500 ms
stayed muted blue after GC. Six stale-layout and out-of-order controls made
no flash changes. See ignored `.build/gc-fix14-38k7kp0y/`,
`.build/gc-physical-exports-xm52m6fu/`,
`.build/gc-live-hover-91f6r90t/`, and
`.build/gc-fix14-guards-bu5r7bd8/`.
These are emulator results; physical validation remains separate.
