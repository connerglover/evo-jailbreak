---
title: Callback resource reload after FlowEVO input
sidebar_position: 23
---

# Callback resource reload after FlowEVO input

This diagnostic concerns the **older, address-fixed callback image** of the
pinned standard FlowCE v2.4 `main1()` port on Evo OS 7.1.0.4421. Its native
image occupies `0x00e65320..0x01000000`, uses unallocated trial RAM, and is
not a hardware package. The separate OS-owned full-image hardware deliverable
still clears RAM on the first splash key. These results do not make that
deliverable safe to run.

## Original first-key lifecycle

The guest USB installer and Home menu start `main1()`, show the FlowEVO
splash, and deliver one key through the SmartPad callback. The key returns
from upstream `GetKey()`, reaches `Console_GetLine()`, and then the callback
slot at `0x200a75e0` changes from the FlowEVO hook to SmartPad's original
`0x00674390`. No AIRCR system reset is recorded in this run.

The new replay resumes the saved post-key guest state **without injecting
another key**. It stops at the firmware's resource-loader stub
`0x00380208`; the firmware word at `0x00380200` names destination
`0x20093000`. A write watchpoint then stops at `0x0047d112`,
`strb.w r6, [r1], #1`, as ROM resource expansion writes the first callback
byte `0x90` to `0x200a75e0`. The source and destination cursors at that
instruction are `0x00613323` and `0x200a75e1`. This shows **how** the
hook is overwritten. The request that caused the OS to reload the resource
has not been isolated.

## Cooperative yield trial

The callback variant replaces one `BL focus_invalidate()` in
`restore_session()` at `0x00e9b714` with `BL evo_input_yield()`.
`focus_invalidate()` is an empty function in this port. The preceding
instructions that clear `focus_hold` and the following
`focus_splash_exit()` call remain intact. The patch is confined to the
address-fixed diagnostic image; it is **not** a source-level fix or a
physical-hardware build.

After key `1`, the callback remains installed at `0x2009c7a0` and the
fiber records two yields and one returned key. On key `2`, the guest reaches
`focus_splash_exit()`, then upstream `Console_GetLine()` and its `GetKey()`.
It subsequently displays [RAM Cleared](evidence/flowevo-callback-postkey-ram-cleared.png),
the callback slot is `0x00674390`, and the trial counters read zero.
The replay checks the reviewed RGB pixel hash of that screen, in addition
to the callback slot and counters.
The emulator reports zero AIRCR requests, so this appears to be a different
reset or reboot path; that mechanism is still unproven. A prior trial
yielded by **replacing** the `focus_hold` clear and survived two keys, but
left an unusable splash/blank UI. The two trials show that the state clear
matters to this replay; they do not establish a safe callback lifecycle.

## Reproduce

From the repository root, with the Phase 3 ARM tools and sibling emulator
installed:

```powershell
python demo/flowce/link_phase3.py --compile-all
python demo/flowce/probe_main_startup.py
python demo/flowce/probe_phase3_guest.py --main-key
$run = ".build/flowce/giac-guest-<printed-run-id>"
python demo/flowce/validate_callback_reload_origin.py $run
python demo/flowce/validate_callback_postkey_yield.py $run
```

The last two commands require the exact `--main-key` run directory because
they verify the carrier bytes, linked addresses, and saved guest states
before replaying. They write ignored working files under
`.build/flowce/callback-reload-validation/` and
`.build/flowce/callback-postkey-yield/`. The compact checked reports are
committed as [resource reload](evidence/flowevo-callback-resource-reload.json)
and [yield trial](evidence/flowevo-callback-postkey-yield.json),
with the loader and write traces beside them.

The emulator has reached `RAM Cleared` in a controlled variant. It has **not**
reproduced the first-key failure of the OS-owned hardware image. Do not
transfer this diagnostic carrier to a physical calculator. The next gate is
to identify the reset path and replace trial RAM with OS-owned memory before
retesting a source-level callback scheduler.
