---
title: Owned FlowEVO callback fiber trial
sidebar_position: 27
---

# Owned FlowEVO callback fiber trial

The full FlowEVO image previously stayed inside one SmartPad callback while
waiting for the first key. Conner's TI-84 Evo running OS 7.1.0.4421 showed
the native splash, then **RAM Cleared** after pressing `5`. The emulator did
not reproduce that failure. This opt-in trial instead lets the program's
main loop wait on a cooperative fiber and returns control to the OS between
SmartPad key callbacks. The fiber's data, heap, and 32 KiB stack live in one
firmware category 0 allocation; an additional 8 KiB is reserved for each
short callback.

## Reproduce in the emulator

From the repository root on Windows, with the supplied 7.1.0.4421 bundle,
Arm GNU Toolchain, Python, and the sibling `ti84evo-emu` checkout and PIC
Newlib build used by the [owned XIP trial](xip-on-interrupt-trial.md):

```powershell
$env:EVO_MAIN_PIC_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_DATA_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_WORK_TRIAL='1'
$env:EVO_MAIN_XIP_RELOC_TRIAL='1'
$env:EVO_MAIN_XIP_SCAN_TRIAL='1'
$env:EVO_MAIN_HEAP_BYTES_TRIAL='200000'
$env:EVO_MAIN_RAM_FILE_TRIAL='1'
$env:EVO_MAIN_ARCHIVE_FILE_TRIAL='1'
python demo/flowce/probe_phase3_guest.py --main-fiber
python demo/flowce/validate_callback_owned_fiber.py <evidence_dir from the first command>
```

The first command builds the roughly 2 MB native ARM image, transfers it as
`GIACTXT` over guest USB, installs the Archive scanner through a guest Python
program, opens SmartPad, traces upstream `main1()`, and saves the splash
state. The second command replays `5`, `1`, and SmartPad's `Y=` Quit key,
then opens usual SmartPad. It checks native key counters, the retained
allocation base, the callback slot, the category 0 descriptor, and zero
guest resets at each step. Full flash, state, logs, and screenshots remain in
the ignored evidence directory; a compact [result record](../../demo/flowce/evidence/flowevo-callback-fiber.json)
and representative screens are committed here.

## Observed result

| Step | Observed guest result |
| --- | --- |
| Open SmartPad | [FlowEVO splash](evidence/flowevo-callback-splash.png) reached through native `main1()`; fiber state `1`, first input wait reached. |
| Press `5` | [Editor](evidence/flowevo-callback-editor.png) appeared; one key event, one input return, two yields and one resume; same OS allocation base `0x200f21f0`. |
| Press `1` | [Digit in editor](evidence/flowevo-callback-typed-one.png); two key events and two input returns. |
| Press `Y=` | Home returned; SmartPad slot was `0x00674390`, guard and cached pointers were zero, category 0 descriptor was zero. |
| Reopen SmartPad | [Usual SmartPad screen](evidence/flowevo-callback-smartpad.png) appeared. |

All replay stages reported zero guest-requested resets. The image was found
at Archive address `0x00e11f10`; the scanner did not rely on that address.
The trial repaired three callback-specific errors discovered by replay: the
new fiber initially lost the PIC `r9` base, the non-PIC input object read
fixed RAM, and the entry wrapper passed an allocator handle instead of the
OS key event. The validator checks the resulting execution path rather than
assuming a successful build implies a working keyboard.

## Hardware and persistence boundary

This **does not establish a working physical FlowEVO build**. The full
callback-fiber image has not been transferred to Conner's calculator. The
physical result remains the earlier direct-mode splash followed by RAM
Cleared on the first key. The emulator has shown one small allocation
surviving callbacks; hardware has only shown bounded allocation and release
within a callback. The [new hardware probe](hardware-callback-lifetime-probe.md)
targets that gap. The category 0 handle may move under pressure, and the
trial deliberately stops if its data base changes. Its cached handle and
base occupy experimental RAM words at `0x2009c7b4` and `0x2009c7c0`; those
are not firmware-defined extension slots. Long sessions, interrupts, ON
cancellation, file writes, storage pressure, and physical cold boot remain
unverified. `Y=` currently abandons the suspended main loop and releases its
allocation; it does not run FlowCE's normal `kill` command or save a session.

This runtime still uses the **volatile SmartPad tile**. A loading-screen
boot rebuilt that tile from firmware on the owner's calculator while archived
carriers survived. The [launcher investigation](launcher-persistence-investigation.md)
shows why a permanent Home tile or unsigned app is a separate firmware
problem: the observed launcher has eight fixed positions, and the emulator's
boot path refused modified OS and SmartPad image bytes. An automatic
reattachment path from retained Archive data has not been demonstrated.
