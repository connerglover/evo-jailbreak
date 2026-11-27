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

## Quit and RAM restore experiments

The first guarded trial, at commit `5be5725`, restored only the diagnostic's
fixed `.data` and `.bss` bytes. Holding 2nd and Y= injected lowercase
`kill` through the upstream input path, and `main1()` returned. In the
recorded `.build/flowce/giac-guest-hp9psr6y/` state, GDB dumps just before
the callback returned matched all 18,824 prelaunch image bytes and all
18,824 temporary-copy bytes exactly. The OS still requested an AIRCR reset.
Tracing showed that a later event re-entered FlowEVO through a cached
callback pointer after its data had been restored. Returning through that
stale image caused a secure fault. Restoring only the callback slot did not
prevent the cached call.

The current opt-in diagnostic addresses that callback re-entry and also
preserves two more trial RAM intervals:

| Region | Use | Restore point |
| --- | --- | --- |
| `0x20100000..0x2010c0dc` | Full-double FlowEVO `.data`/`.bss` in the current linked diagnostic | Before native callback return |
| `0x200c4c00..0x200d5000` | Trial heap through the observed graph `_sbrk` cursor | Before native callback return |
| `0x2016d000..0x20170000` | Top 12 KiB of the relocated trial callback stack | In assembly, after switching back to the OS stack |

Saved-state intervention in `.build/flowce/giac-guest-kf62sqxc/` first
isolated this combination: restoring the stack alone still displayed
`RAM Cleared`; restoring the lower heap interval and stack together displayed
the normal SmartPad screen. A separate earlier heap-only intervention still
reset through the stale callback. The current diagnostic copies the heap and
stack bytes at the start of its first callback, restores them at Quit, clears
the scratch, restores the SmartPad
callback slot, and sends any later cached calls directly to the original
handler. The scratch ranges are checked for nonzero bytes before use. This
check is **not** proof that the OS has granted those addresses.
The earlier saved-state interventions on this page used the old stack at
`0x2017d000..0x20180000`. A later write watchpoint proved that the OS writes
into that interval during integral steps, corrupting a return address. The
[full-double investigation](full-double-integration.md) records the newer
emulator-only placement and its evidence boundary.

### Reproduce the emulator result

Build the [direct main-loop diagnostic](main-direct-diagnostic.md) first.
Then, in PowerShell from the repository root:

```powershell
$env:EVO_MAIN_RAM_RESTORE_TRIAL = '1'
python demo/flowce/probe_phase3_guest.py --main-direct
Remove-Item Env:EVO_MAIN_RAM_RESTORE_TRIAL
python demo/flowce/probe_main_quit.py '.build/flowce/giac-guest-hrzeg58e'
```

Substitute the `evidence_dir` printed by the first command in the last
command. The Quit probe copies the matching flash file and uses saved guest
states to press 2nd+Y= for upstream `kill`, press SmartPad's Y=/Quit key,
and reopen SmartPad from Home. It checks zero AIRCR resets at each step,
different SmartPad/Home screenshots, an **identical** SmartPad screenshot
after reopening, and the original callback slot `0x00674390`. It writes
`quit-summary.json`, three screenshots, logs, and saved states in the
ignored evidence directory.

The recorded run `.build/flowce/giac-guest-hrzeg58e/` passed. Its
[SmartPad screen after native Quit](evidence/flowevo-quit-smartpad.png)
matches the reopened screen byte for byte; the
[Home grid after Y=/Quit](evidence/flowevo-quit-home.png) is distinct.
The callback slot was `0x00674390`, and the emulator recorded zero AIRCR
resets. This establishes a repeatable emulator exit route for the tested
three-expression diagnostic. It does **not** establish a 1:1 FlowEVO port,
safe SRAM ownership, persistence, or physical-hardware operation.

### Graph heap boundary and Quit

The original expanded backup stopped at `0x200d0000`. In the graph run,
newlib's linked `_sbrk` cursor reached `0x200d5000`; 1,605 bytes in that
upper 20 KiB were modified during graphing. The old Quit left 1,597 of those
bytes changed even though SmartPad reopened without a reset. The newer trial
backs up the full `0x200c4c00..0x200d5000` interval. Its scratch copy plus
the 12 KiB callback stack copy occupies `0x20130000..0x20143400`.

To reproduce after the [Archive-enabled main-loop replay](session-archive-transport.md#live-upstream-sessionxw-save-and-fresh-boot-restore), run:

```powershell
python demo/flowce/probe_main_graph_quit.py '.build/flowce/giac-guest-XXXX'
```

The validator checks matching guest flash/state pairs, leaves the graph with
Clear, invokes upstream `kill`, returns through SmartPad to Home and reopens
it. GDB compares the upper heap before launch and after Quit, verifies the
scratch copy is zero at both points, and records the graph `_sbrk` cursor.
The recorded [result](../../demo/flowce/evidence/flowevo-graph-quit-heap.json)
restored all 20,480 upper-heap bytes with zero AIRCR resets. Comparing the
**entire** heap to the earlier Home snapshot still found one byte different
at `0x200ca7d2`; the Home state precedes the SmartPad callback, so it is
not an exact callback-entry comparison.

In this one emulator prelaunch state, the enlarged scratch range was zero,
while preexisting nonzero data began only `0x450` bytes later at
`0x20143850`. That margin is too narrow to infer ownership, especially when
the OS may use zeroed RAM later. An earlier discarded broader backup
overwrote 14,639 preexisting nonzero bytes. The current scratch, indexed
framebuffer, remaining heap/stack space, and all untested paths still need
OS-backed ownership and pressure tests before any large image can be sent
to a calculator.

The [OS handle arena audit](os-arena-audit.md) tests a firmware allocation
path against this diagnostic's exact image size. The 256 KiB request
succeeds in one emulator Home state, but it returns an indirect handle; it
does not grant a stable address for these fixed sections. A later guest-key
replay found that the OS moved a marked allocation into FlowEVO's fixed
`.bss`, where the diagnostic zeroed it after native entry. This is an
observed live-object collision, not merely a theoretical overlap. It
does not establish a physical-hardware loader.

Allocating the arena as a Python `bytearray` in the launcher has an existing
negative result: the [Python-owned callback probe](../LAUNCHER_HOOK.md#ram-owned-record-experiment)
was moved by guest memory compaction after Python exited and reset on the
next callback. That result concerns a small callback record, but it rules out
assuming a raw pointer into the installer's Python heap stays stable for the
large app. A stable OS allocation or reservation contract remains to be
identified and tested.
