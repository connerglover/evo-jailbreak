---
title: OS allocated callback stack trial
sidebar_position: 26
---

# OS allocated callback stack trial

The [OS handle arena audit](os-arena-audit.md) showed that category 1 data
moved into FlowEVO's fixed `.bss` before SmartPad's native callback. A
separate category 0 request returned a single block that stayed at its
address through the tested SmartPad launch. The firmware rejected a second
category 0 request while the first was live. Calling the firmware's release
routine cleared the descriptor slot and allowed a new request in the same
emulator state. These are observations of internal OS 7.1.0.4421 behavior,
not a supported allocation ABI or a hardware guarantee.

An **opt-in emulator diagnostic** now uses that path for its callback stack.
The SmartPad callback starts on the original OS stack, asks the OS for a
32 KiB category 0 block via `0x00451020`, reads the block's address through
the returned handle, and switches SP into it. After the native call returns,
it switches back to the original OS stack and passes the handle to the
firmware release routine at `0x0044ec6c`. Allocation failure stops at a
debugger breakpoint. The default build keeps the earlier trial stack.

## Reproduce

From the repository root with the pinned firmware bundle, Arm GNU
Toolchain, Python, and sibling `ti84evo-emu` checkout:

```powershell
$env:EVO_MAIN_RAM_FILE_TRIAL='1'
$env:EVO_MAIN_RAM_RESTORE_TRIAL='1'
$env:EVO_MAIN_ARCHIVE_FILE_TRIAL='1'
$env:EVO_MAIN_OS_STACK_TRIAL='1'
python demo/flowce/probe_phase3.py --scope all --jobs 4
python demo/flowce/probe_phase3_guest.py --main-direct
Remove-Item Env:EVO_MAIN_RAM_FILE_TRIAL
Remove-Item Env:EVO_MAIN_RAM_RESTORE_TRIAL
Remove-Item Env:EVO_MAIN_ARCHIVE_FILE_TRIAL
Remove-Item Env:EVO_MAIN_OS_STACK_TRIAL

$run='.build/flowce/giac-guest-<run-id>'
python demo/flowce/probe_main_quit.py $run `
  --start-flash "$run/main-direct-third.flash" `
  --start-state "$run/main-direct-third.state"
python demo/flowce/probe_main_steps.py $run
python demo/flowce/probe_main_graph_quit.py $run
python demo/flowce/validate_os_owned_stack.py $run
```

Replace `<run-id>` with the directory printed by the main-direct probe.
The validator copies matching flash snapshots for its instruction traces,
reads a saved native CPU state through GDB, checks the OS allocation
descriptor before launch and after Quit, and requires the other guest
validators' successful reports. Its [committed result](../../demo/flowce/evidence/flowevo-owned-stack.json)
was reproduced from `.build/flowce/giac-guest-22j7f4kw`.

## Observed result

- The guest trace entered firmware allocator `0x00451020` on SmartPad launch
  and release routine `0x0044ec6c` after upstream `kill`.
- While the upstream main loop waited for input, SP was `0x200f9e50`, within
  the returned 32 KiB block `0x200f21f0..0x200fa1f0`. The descriptor's
  category 0 slot held `0x200f21e8`, the block's header address.
- Before launch and after Quit, the category 0 slot was zero and the
  allocator handle count was 694. The Quit path returned to the original
  SmartPad, and reopening it matched the earlier screen.
- The original derivative and integral steps, graph, graph Quit, and the
  three-expression upstream console replay passed with zero AIRCR resets.

This removes one unowned callback stack range from the **trial path**. It
does not fix the demonstrated collision between FlowEVO's fixed `.bss` and
a moved OS object, nor does it grant the indexed framebuffer, heap, data,
scratch, or Archive placement. The category 0 block was observed as a
single allocation in one emulator lifecycle; OS use, pressure, sleep,
physical hardware, and firmware updates can change its availability or
movement. A later [small callback probe](hardware-owned-arena-probe.md)
passed a 32 KiB category 0 allocation and release on the owner's hardware;
it did not run this large-image stack trial or measure pressure and movement.
This full-image trial remains emulator-only. A 1:1 FlowEVO release still needs
relocatable mutable data, OS-granted memory for the other regions, completed
platform services, and full parity validation.
