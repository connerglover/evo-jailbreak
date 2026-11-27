---
title: FlowEVO diagnostic RAM ownership
sidebar_position: 24
---

# FlowEVO diagnostic RAM ownership

The upstream FlowEVO `main1()` diagnostic links `.data` and `.bss` at fixed
nonsecure SRAM addresses. They are **trial addresses**, not memory granted by
Evo OS 7.1.0.4421. An emulator audit found data at those addresses before
the native callback started. This is a concrete collision risk and blocks a
physical hardware package for the large image.

## Reproduce

First run the [direct main-loop probe](main-direct-diagnostic.md). Pass the
`evidence_dir` printed by that command to the audit:

```powershell
python demo/flowce/probe_phase3_guest.py --main-direct
python demo/flowce/audit_main_memory.py .build/flowce/giac-guest-<run-id>
```

The audit reads section bounds from `attempt-1.elf` and uses GDB against two
saved emulator states: `home.state` immediately before SmartPad launch, and
`main-direct-third.state` after three calculations. It dumps only the image's
`.data`/`.bss` range and writes `ram-ownership-summary.json` and the two raw
dumps into the ignored run directory. It does not alter the guest states.

## Observed on OS 7.1.0.4421 in the emulator

The recorded run is `.build/flowce/giac-guest-byb1ujzq/`:

| Section | Fixed range | Preexisting nonzero bytes before launch | Those bytes different after three calculations |
| --- | --- | ---: | ---: |
| `.data` | `0x20100000..0x201008bb` | 292 | 290 |
| `.bss` | `0x201008c0..0x20104987` | 4,242 | 4,229 |

For example, the word at `0x20101000` was `2` at Home and `0` after the
diagnostic initialized `.bss`. The firmware and emulator map this range as
nonsecure SRAM, but neither has granted it to FlowEVO. Some preexisting
bytes may have been temporary or stale; this audit does **not** identify the
owners or prove that the overlap caused the later `RAM Cleared` screen when
the diagnostic tried to exit. It does prove the address range was already
populated and that the current fixed-memory image cannot be presumed safe.

The image also uses fixed SRAM for the indexed framebuffer, heap, and stack.
Their ownership has not been established by this section audit. A hardware
candidate needs an OS-backed allocation or another demonstrated reservation,
bounded peak-use measurements, and a clean return to Home that preserves
guest files and launcher state.

## Follow-up read trace

The sibling emulator's `evo-cli run` now supports a repeatable
`--watch-read A..B` option. In a saved, experimental Quit handoff state, a
watch on the whole diagnostic `.bss` range first stopped at FlowEVO's own
`evo_app_main()` event-counter read of `0x2010460c` (`pc=0x00fb45ec`, cycle
`4071035014`). The next stop was the native `sync_screen()` path reading
`0x20103ad0` (`pc=0x00ec11e0`). A watch on `0x201008c0..0x20100900`
then ran for 50 million
cycles without a matching read, as did a four-byte watch on the previously
populated word at `0x20101000`. Those negative results cover only that
emulator state and time window. They do not establish that the words are
unused by the OS or safe to overwrite. The broad watch demonstrates why
reads must be attributed by program counter before treating a hit as an OS
access.

To repeat the read instrumentation on a saved state, use the same flash file
that produced it:

```powershell
..\ti84evo-emu\target\release\evo-cli.exe run `
  info\os-archives\TI84Evo_Bundle_7.1.0.4421.84b2 `
  --flash-file <matching-flash> --load-state <saved-state> `
  --watch-read 0x201008c0..0x20100900 --max-cycles 50000000
```

The watchpoint is a diagnostic aid, not a memory reservation. The previous
section's overwrite evidence still prevents shipping this fixed-memory
image to hardware.

## Guarded section-restore experiment

An opt-in, emulator-only build tests whether restoring **only** the
diagnostic's fixed `.data` and `.bss` bytes permits a clean SmartPad exit.
It snapshots those bytes before the callback first touches its globals,
refuses a scratch range that already contains nonzero bytes, and clears the
scratch copy after restoration. Holding 2nd and Y= injects lowercase
`kill` through the upstream input path. The original `main1()` Quit branch
then returns. The trial also passes the original SmartPad callback's
observed `0xec07` context value and a return value of `1` to its caller.

This is a diagnostic, not a hardware loader: the scratch address is still
unreserved, the indexed framebuffer, heap, and callback stack are not
restored, and the file stubs still discard session writes. Enable it only
for an emulator run:

```powershell
$env:EVO_MAIN_RAM_RESTORE_TRIAL = '1'
python demo/flowce/probe_phase3_guest.py --main-direct
Remove-Item Env:EVO_MAIN_RAM_RESTORE_TRIAL
```

Set `$evidence` to the directory printed by the probe. Continue from its
third-calculation state on a **copy** of its matching flash file:

```powershell
$evidence = '.build/flowce/giac-guest-hp9psr6y'
$flash = Join-Path $evidence 'restore-quit.flash'
Copy-Item (Join-Path $evidence 'attempt-1-pad-4-2.flash') $flash
..\ti84evo-emu\target\release\evo-cli.exe run `
  info\os-archives\TI84Evo_Bundle_7.1.0.4421.84b2 `
  --flash-file $flash `
  --load-state (Join-Path $evidence 'main-direct-third.state') `
  --keys '+r1c5 +r1c4 wait=150 -r1c4 -r1c5' `
  --max-cycles 50000000 `
  --save-state (Join-Path $evidence 'restore-quit.state') `
  --screenshot (Join-Path $evidence 'restore-quit.png')
```

The recorded guarded run is `.build/flowce/giac-guest-hp9psr6y/`. A
breakpoint just after the trial's copy-back at `0x00fb45ea` was reached at
cycle `4052073505`, proving `main1()` returned. GDB dumps from that state
and `home.state` differed in **zero** bytes across the image's 18,824-byte
`.data`/`.bss` range and **zero** bytes in its 18,824-byte scratch range.
Continuing the callback nevertheless produced one emulator-recorded
`AIRCR.SYSRESETREQ` and the TI startup splash. Thus those section bytes
alone do not explain the failed handoff. The trial leaves several other
memory ranges and OS lifecycle effects unresolved; the reset's specific
cause remains unproven.

A broader, discarded experiment tried to save the indexed framebuffer and
heap as well. Its larger scratch range contained 14,639 preexisting nonzero
bytes in that run's Home state, so clearing it invalidated the test. This is
why a zero check on a single state is only a guard for a diagnostic run, not
proof of ownership or a substitute for an OS allocation.
