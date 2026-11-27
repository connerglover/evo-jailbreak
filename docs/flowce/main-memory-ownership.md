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
