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
then opens usual SmartPad. It also boots a fresh emulator from the saved
flash, reinstalls the guest scanner, and checks the callback image loads the
same session bytes. A separate replay enters `1+1` through five callback
key events, checks the result `2`, and saves both history rows on Quit. It
also opens the original graph viewer for `x²+1` and checks that Quit unwinds
through the graph and saves before releasing memory. An Alpha+Y= guest route
opens the F1 Algebra menu, selects Factor, evaluates `factor(2)`, and saves
on 2nd+Y= Quit. It
checks native key counters, the retained allocation
base, the callback slot, the category 0 descriptor, the normal `main1()`
return, a CRC-valid Archive session containing the typed `1`, and zero guest
resets at each step. Full flash, state, logs, and screenshots remain in
the ignored evidence directory; a compact [result record](../../demo/flowce/evidence/flowevo-callback-fiber.json)
and representative screens are committed here.

## Observed result

| Step | Observed guest result |
| --- | --- |
| Open SmartPad | [FlowEVO splash](evidence/flowevo-callback-splash.png) reached through native `main1()`; fiber state `1`, first input wait reached. |
| Press `5` | [Editor](evidence/flowevo-callback-editor.png) appeared; one key event, one input return, two yields and one resume; same OS allocation base `0x200f21f0`. |
| Press `1` | [Digit in editor](evidence/flowevo-callback-typed-one.png); two key events and two input returns. |
| Press `Y=` | FlowCE's console Quit path returned from `main1()` and saved session generation 1 with history `1`; no save failures. Home returned; SmartPad slot was `0x00674390`, guard and cached pointers were zero, category 0 descriptor was zero. |
| Reopen SmartPad | [Usual SmartPad screen](evidence/flowevo-callback-smartpad.png) appeared. |
| Fresh boot and guest reinstall | The scanner reattached the callback image; `evo_archive_load_calls=1`, generation 1, and restored session bytes matched the saved record. |
| Calculate `1+1` | [Native result `2`](evidence/flowevo-callback-calculation.png) appeared. The five input returns and five OS key events left the fiber waiting, the allocation live, and the hook installed. |
| Quit after calculation | Archive generation 1 held `1+1`; generation 2 held `1+1`, `2`. Normal Quit restored usual SmartPad's slot. |
| Graph `x²+1` | The [native graph viewer](evidence/flowevo-callback-graph.png) appeared while the fiber was waiting outside the console. |
| Quit from graph | The bounded upstream unwind returned from `main1()`, saved generation 3 with `x^(2)+1`, `x^2+1`, `plot(x^2+1)`, and `Graph`, released the OS allocation, and reopened usual SmartPad. |
| Alpha+Y=, F1 Algebra | The guest delivered raw token `0xe025` and the [original Algebra menu](evidence/flowevo-callback-menu.png) appeared. |
| Select Factor | Down, Down, Enter inserted `factor(□)`; typing `2` and Enter gave [native result `2`](evidence/flowevo-callback-factor.png). Guest history was `factor(2)`, `2`. |
| Quit from menu or with 2nd+Y= | Y= from the open menu and 2nd+Y= from the editor each returned through normal `main1()`, wrote a checked Archive record, released RAM, and restored the original SmartPad slot. |

All replay stages reported zero guest-requested resets. The image was found
at Archive address `0x00e11ed0` in this rebuilt image; the scanner did not rely on that address.
The trial repaired three callback-specific errors discovered by replay: the
new fiber initially lost the PIC `r9` base, the non-PIC input object read
fixed RAM, and the entry wrapper passed an allocator handle instead of the
OS key event. The validator checks the resulting execution path rather than
assuming a successful build implies a working keyboard.

## Hardware and persistence boundary

This **does not establish a working physical FlowEVO build**. The full
callback-fiber image has not been transferred to Conner's calculator. The
physical result for a full image remains the earlier direct-mode splash
followed by RAM Cleared on the first key. The emulator has shown the full
image allocation surviving the replayed callbacks; the
[small hardware probe](hardware-callback-lifetime-probe.md) returned a
conditional `NATIVE 95` for one 32 KiB allocation across two callbacks.
The category 0 handle may move under pressure, and the
trial deliberately stops if its data base changes. Its cached handle and
base occupy experimental RAM words at `0x2009c7b4` and `0x2009c7c0`; those
are not firmware-defined extension slots. A separate
[ON cancellation trial](callback-on-cancellation.md) interrupts one native
factorization and restores the firmware ON callback on Quit in the emulator.
Long sessions, other interrupts, physical ON timing, file writes, storage
pressure, and physical cold boot remain unverified. From the console's key
wait, `Y=` delivers FlowCE's Quit token,
runs its normal session save, and returns from `main1()` before the
allocation is released. From the graph viewer or F1 menu, Quit first sends
upstream Exit to close the nested screen, then sends Quit at the console.
The callback allows at most three upstream deliveries before immediate
cleanup; other nested screens and the fallback path have not been validated
for session saving. The emulator's guest event mapping gives Alpha+Y= the
F1 token `0xe025` and 2nd+Y= the Quit token `0xe02f`. These combinations
have not been checked on the owner's physical calculator with the full image.

This runtime still uses the **volatile SmartPad tile**. A loading-screen
boot rebuilt that tile from firmware on the owner's calculator while archived
carriers survived. The [launcher investigation](launcher-persistence-investigation.md)
shows why a permanent Home tile or unsigned app is a separate firmware
problem: the observed launcher has eight fixed positions, and the emulator's
boot path refused modified OS and SmartPad image bytes. An automatic
reattachment path from retained Archive data has not been demonstrated.
The exact tested image and scanner are packaged in the
[later hardware trial](hardware-callback-full-image-trial.md); that guide
does not record a physical run of the full callback image.
The separate [downloaded-script replay](callback-archive-script-trial.md)
checks the original File menu and native script execution through this same
callback image in the emulator.
