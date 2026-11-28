---
title: OS allocated FlowEVO work memory trial
sidebar_position: 32
---

# OS allocated FlowEVO work memory trial

This **emulator diagnostic** extends the [PIC data trial](pic-owned-data-trial.md)
so a single OS category 0 allocation holds the mutable image, indexed
framebuffer, bounded C heap, and callback stack. The native image still enters
through Archive, Python, and the SmartPad launcher hook. It uses upstream
FlowCE 2.4 `main1()` and the FlowEVO display and input adapters.

| Region | Bytes | Emulator address in this run |
| --- | ---: | --- |
| Initialized data plus `.bss` | 96,636 | `0x200f21f0` |
| Indexed framebuffer | 76,800 | `0x20109b6c` |
| Bounded C heap | 100,000 | `0x2011c76c` |
| Reserved callback stack | 32,768 | top `0x2013ce08` |
| **OS request** | **306,204** | `0x200f21f0..0x2013ce0c` |

The stack top is rounded down to eight bytes. The loader uses the original OS
stack while requesting and initializing the block, then switches to the new
stack before calling FlowEVO. The indexed framebuffer and `_sbrk` heap base
are computed from the returned data pointer. The callback restores its
original `r9` and stack when it returns and releases the OS handle. A
post-exit guard passes any already queued callback to the original SmartPad
handler. The separate Quit replay exercises this path.

## Reproduce in the emulator

Use the pinned OS 7.1.0.4421 bundle, Arm GNU Toolchain 14.2.1, Python, WSL,
and the sibling `ti84evo-emu` checkout. From the repository root:

```powershell
python demo/flowce/probe_phase3.py --scope all --jobs 4
python demo/flowce/probe_upstream_ui.py --all
python demo/flowce/probe_pic_compile.py --scope all --jobs 4 --nontext-data
python demo/flowce/probe_pic_support.py --nontext-data
wsl --exec bash demo/flowce/build_pic_newlib_wsl.sh --nontext-data
$env:EVO_MAIN_PIC_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_DATA_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_WORK_TRIAL='1'
python demo/flowce/probe_phase3_guest.py --main-direct
python demo/flowce/validate_pic_owned_data.py `
  .build/flowce/giac-guest-<run-id>
python demo/flowce/probe_main_quit.py `
  .build/flowce/giac-guest-<run-id> `
  --start-flash .build/flowce/giac-guest-<run-id>/before-smartpad.flash `
  --start-state .build/flowce/giac-guest-<run-id>/main-direct-third.state
python demo/flowce/probe_main_graph_quit.py `
  .build/flowce/giac-guest-<run-id>
Remove-Item Env:EVO_MAIN_PIC_OWNED_WORK_TRIAL
Remove-Item Env:EVO_MAIN_PIC_OWNED_DATA_TRIAL
Remove-Item Env:EVO_MAIN_PIC_TRIAL
```

Use the run directory printed by the guest command. The validator repeats
startup from the saved Home state, breaks at `evo_app_main`, checks the OS
handle, `r9`, and callback stack pointer, then compares the entire initialized
RAM image against an independent relocation of the ELF. It also reads the
indexed framebuffer pointer and console history from a later guest state.
The [memory result](../../demo/flowce/evidence/flowevo-pic-owned-work.json)
includes image, firmware, and Newlib hashes. The
[Quit result](../../demo/flowce/evidence/flowevo-pic-owned-work-quit.json)
checks the allocator descriptor, firmware release trace, and reopened screen.
The [graph Quit result](../../demo/flowce/evidence/flowevo-pic-owned-work-graph-quit.json)
checks the same lifecycle after graph use.

## Observed result

The 2,018,668-byte native image reached upstream `main1()` through SmartPad.
The 306,204-byte category 0 request returned a data base of `0x200f21f0`,
distinct from the linked `0x20100000`. The validator compared 77,016
initialized bytes, including 4,246 adjusted RAM pointers. It inspected
12,085 relocation records and found the five expected flash-resident loader
and entry bounds literals. Fifteen guest stages reported zero resets.

The visible run produced `1+1=2`, `2+3=5`, `(2+3)*2=10`, a factor menu result,
`X^(2)+1` to `X^2+1`, and graph pan, zoom, trace, and table interactions.
The Quit replay entered firmware release `0x0044ec6c`. The allocator slot
was empty before launch, held one handle during FlowEVO, and was empty after
Quit and after reopening SmartPad; the handle count went `694 → 695 → 694`.
The original SmartPad screen reopened with the same screenshot hash and no
guest reset. The graph path used 67,732 bytes of the bounded heap before
returning to the console and taking the same successful Quit path.

![FlowEVO arithmetic with OS allocated work memory](evidence/flowevo-owned-work-arithmetic.png)

![FlowEVO graph with OS allocated work memory](evidence/flowevo-owned-work-graph.png)

## Evidence boundary and remaining work

The owner's physical calculator passed the separate
[96,624-byte category 0 probe](hardware-owned-arena-96k-probe.md), reporting
`NATIVE 42`, usual SmartPad, `NATIVE 91`, usual SmartPad. **It has not run a
306,204-byte allocation or this large native image.** A
[bounded calculator test for 306,196 bytes](hardware-owned-arena-306k-probe.md)
is ready, eight bytes below the Quit-enabled image's request. Its result
will be a near-budget capacity check, not proof of this exact image size.
The emulator allocation
does not establish available RAM, handle stability under pressure, or safe
sleep and cold-boot behavior on hardware.

The direct-poll diagnostic still uses firmware-specific display and launcher
addresses, an exact measured Archive code position, 30 placeholder platform
services, and four disabled Giac functions. Storage and other OS scratch
areas are not fully owned. The console and graph emulator Quit paths passed; repeated
sessions and hardware capacity need separate validation before this can be
packaged for the calculator as a full FlowEVO release.
