---
title: FlowEVO upstream steps diagnostic
sidebar_position: 27
---

# Upstream derivative and integral steps through SmartPad

FlowEVO is a TI-84 Evo port of Tommy Bell's FlowCE, written by Codex under
Conner Glover's supervision. The pinned standard v2.4 build includes the
original `focus_steps.cc` and `steps.cc` path. This diagnostic reaches that
path through the guest Evo keypad and upstream `main1()` in the emulator.

## Reproduce

Build the Phase 3 prerequisites, then run from the project root:

```powershell
$env:EVO_MAIN_RAM_FILE_TRIAL='1'
$env:EVO_MAIN_RAM_RESTORE_TRIAL='1'
$env:EVO_MAIN_ARCHIVE_FILE_TRIAL='1'
python demo/flowce/probe_phase3.py --scope all --jobs 4
python demo/flowce/probe_phase3_guest.py --main-direct
python demo/flowce/probe_main_steps.py '.build/flowce/giac-guest-XXXX'
```

Use the evidence directory printed by the first command. The second command
copies the flash, resumes the guest immediately after three upstream
calculations, enters `X²`, opens the original calculus card with F2, selects
Derivative, evaluates `diff(ans(),X)` to `2*X`, and presses Enter for steps.
The emulator trace records native instructions at the linked
`focus_steps()` entry. The displayed [Power rule](../../demo/flowce/evidence/flowevo-steps-power-rule.png)
is the original FlowCE layout and rule. Right moves to the
[answer panel](../../demo/flowce/evidence/flowevo-steps-answer.png); Enter
[returns to the calculation](../../demo/flowce/evidence/flowevo-steps-return.png).
The validator checks the exact guest RAM history, all three screenshots
against committed guest references, the SmartPad hook, and zero AIRCR resets.
The validator copies the source flash for a second case. It enters `X²`,
selects Integral from FlowCE's calculus card, and evaluates `∫Ans dX` to
`X³/3+C` on the [answer screen](../../demo/flowce/evidence/flowevo-integral-answer.png).
Enter opens its original [Power rule](../../demo/flowce/evidence/flowevo-integral-power-rule.png).
Right shows the [final answer](../../demo/flowce/evidence/flowevo-integral-final.png),
and Enter [returns to the calculation](../../demo/flowce/evidence/flowevo-integral-return.png).
This case also traces native `focus_steps()` instructions, checks all four
guest screenshots, retains the SmartPad hook, and records zero AIRCR resets.
The checked [summary](../../demo/flowce/evidence/flowevo-steps-summary.json),
screenshots, emulator logs, RAM dumps, and trace are written
into the run's ignored evidence directory. The
[full-double and stack investigation](full-double-integration.md) explains
the defects uncovered by this path.

## Evidence boundary

This proves two Power-rule examples and their navigation in the supplied OS
7.1.0.4421 emulator. The screenshot references are **Evo guest outputs**,
not captured CE hardware screens; the validator does not claim pixel parity
with FlowCE on the Plus CE. Other derivatives, integrals, methods, F4
alternatives, ON cancellation, memory pressure, and physical TI-84 Evo
behavior remain untested. The linked diagnostic still uses unowned RAM and
address-fixed Archive code, so it must not be installed on the calculator.
