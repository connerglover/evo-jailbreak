---
title: Post-splash cleanup checkpoint
sidebar_position: 52
---

# Post-splash cleanup checkpoint

The first full-image launch and the splash-exit bypass both reached the
FlowEVO splash on the calculator, but pressing **5** cleared RAM. The
[earlier isolation](hardware-splash-exit-isolation.md) shows that the first
`focus_splash_exit` call alone is not the cause.

This second diagnostic retains that splash-exit bypass. It changes one more
four-byte Thumb instruction at linked address `0x00f1f456`: the call to
`answer_simplify` becomes a branch to the existing `main1` cleanup epilogue
at `0x00f1f4e0`. The branch runs only after `restore_session` returns from
the splash key wait. FlowEVO then returns through the existing SmartPad hook
cleanup, restores the original callback, and releases its OS allocation.
The diagnostic does **not** start the editor.

The [manifest](../../deliver/FLOWEND/manifest.json) records both byte edits:
the prior image SHA-256 is
`73891fc9610fbfc60d7dd1671da7ec90f9a7291a73f882a0d4f536ce814a9f49`;
the checkpoint image SHA-256 is
`4b25c621dd700cbe8526e7d55028b92280bacee2d614b29c6b75748003ba9c34`.
The second edit changes `c9f739fd` to `43e000bf`, a 16-bit branch followed
by a Thumb NOP. The builder checks the old call, target epilogue, and branch
offset before making the carrier.

## Emulator result

The [validator](../../demo/flowce/validate_post_splash_checkpoint.py) sent
[`GIACEND.8mp2`](../../deliver/FLOWEND/GIACEND.8mp2) and
[`ENDRUN.py`](../../deliver/FLOWEND/ENDRUN.py) through fresh guest USB,
installed the native SmartPad callback, and opened the
[splash](evidence/flowevo-post-splash-checkpoint.png). Pressing **5**
executed the [traced branch and cleanup epilogue](../../deliver/FLOWEND/checkpoint-trace.log).
The [record](../../deliver/FLOWEND/validate.json) shows the OS allocation
returning from handle 695 to baseline 694, the normal Quit marker, usual
[SmartPad after reopening](evidence/flowevo-post-splash-usual-smartpad.png),
and zero guest resets. This is emulator evidence only.

## What a physical result would distinguish

If the first key returns to usual SmartPad without a RAM clear, the physical
failure is in work that this branch skips: `answer_simplify`, angle setup,
second `focus_init`, console drawing, or editor startup. If RAM still clears,
the cause is before this branch or independent of those later calls. This
includes the key wait, session restoration, or an interrupt/device behavior
while the key is pressed. Neither outcome alone identifies an exact faulting
instruction. The firmware's matrix keypad uses IRQ 13; the separate ON-key
callback uses IRQ 0, so this test does not assume that a **5** press enters
the ON callback.

## Optional calculator check

On 2026-11-28, the owner ran this checkpoint and reported **another RAM
reset**. Do not repeat it. The result means skipping the work after
`restore_session` is insufficient to prevent the physical reset. It does not
distinguish the key wait itself from the remainder of `restore_session` or an
interrupt that happens during the key press. The steps below record the
procedure that was offered; they are not a request to run it again.

1. Open SmartPad once and confirm it shows its usual screen. In **Mem
   Management/Delete → Python Programs**, check whether `GIACSKP MPY`
   survived the last RAM clear. If present, remove only that module to free
   Archive space. Keep the computer copy of it.
2. Send [`GIACEND.8mp2`](../../deliver/FLOWEND/GIACEND.8mp2) with WebTILP.
   Send [`ENDRUN.py`](../../deliver/FLOWEND/ENDRUN.py) as a Python program.
3. Run **ENDRUN** once. Expected: `NATIVE 42`. If it differs, stop without
   opening SmartPad.
4. Quit Python, open SmartPad, and expect the FlowEVO splash. Press **5**
   once. If the calculator resets or says **RAM Cleared**, stop and report it.
5. If it does not reset, press **Y=** once to return Home, then reopen
   SmartPad. Expected: the **usual SmartPad screen**. Report the exact
   sequence, including whether pressing 5 itself changed the display.

A `NATIVE 42` installer result or visible splash does not establish that the
checkpoint returned safely. The result to observe is what happens after one
**5** press and whether usual SmartPad reopens.

## Rebuild and replay

From the repository root, with Python 3, Arm GNU Toolchain, the supplied OS
bundle, and sibling `../ti84evo-emu` checkout:

```powershell
python demo/flowce/build_post_splash_checkpoint.py
python demo/flowce/validate_post_splash_checkpoint.py
```

The builder derives the image from the physically tried
[`FLOWSKIP` carrier](../../deliver/FLOWSKIP/manifest.json), checks its hash,
and uses the same guest scanner template. The validator checks transfer
hashes, one aligned Archive image, hook installation, branch execution,
allocation release, callback restoration, normal SmartPad pixels, and zero
guest resets. Its `.build/` states and logs are disposable; the manifest,
trace, screenshots, and JSON above are the retained evidence.
