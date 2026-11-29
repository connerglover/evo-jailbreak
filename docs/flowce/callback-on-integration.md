---
title: ON cancellation with steps and forms
sidebar_position: 69
---

# ON-enabled callback integration

One **ON-enabled full FlowEVO image** now passes the timed cancellation,
worked-step, and answer-form replays together in the emulator on OS
7.1.0.4421. Its native image SHA-256 is
`d22cddcb3eeef5859664d6e7e2cab454ee591ff78c1be303e2bd97dbd97b7722`.
This is an integrated candidate, separate from the pinned `deliver/FLOWCB`
diagnostic kit, which does not include the ON hook.

The [ON replay](callback-on-cancellation.md) observed one ON press during
native `factor(x^99-1)` and displayed **Interrupted**. It saved that result,
restored the firmware ON callback at `0x0015f121` before releasing the OS
allocation, and reopened usual SmartPad. In the same exact image, the
[step-method replay](callback-steps-methods.md) traversed all pages for five
derivative/integral cases, while the [answer-form replay](callback-answer-forms.md)
cycled six numeric, algebraic, trig, and antiderivative-check results back
to their originals. Each checked case saved its expression and answer on
normal Quit, restored SmartPad, and reported zero guest resets. The compact
[integration result](../../demo/flowce/evidence/flowevo-callback-on-integration.json)
checks that all three suite records name the same image.

## Reproduce

From the repository root, with the toolchain and bundle described in the
[callback build guide](hardware-callback-full-image-trial.md#rebuild-and-validate):

```powershell
$env:EVO_MAIN_PIC_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_DATA_TRIAL='1'
$env:EVO_MAIN_PIC_OWNED_WORK_TRIAL='1'
$env:EVO_MAIN_XIP_RELOC_TRIAL='1'
$env:EVO_MAIN_XIP_SCAN_TRIAL='1'
$env:EVO_MAIN_HEAP_BYTES_TRIAL='200000'
$env:EVO_MAIN_RAM_FILE_TRIAL='1'
$env:EVO_MAIN_ARCHIVE_FILE_TRIAL='1'
$env:EVO_MAIN_ON_TRIAL='1'
python demo/flowce/probe_phase3_guest.py --main-fiber
$run = (Get-ChildItem .build/flowce -Directory -Filter 'giac-guest-*' |
  Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName
python demo/flowce/validate_callback_owned_fiber.py $run
python demo/flowce/validate_callback_on_cancel.py $run
python demo/flowce/validate_callback_steps_methods.py $run --no-publish
python demo/flowce/validate_callback_answer_forms.py $run --no-publish
python demo/flowce/validate_callback_on_integration.py $run
```

`--no-publish` keeps this candidate's screenshot and result files in its
ignored run directory, leaving the committed non-ON reference evidence
unchanged. The integration command checks the image identity, suite counts,
answers, screenshot hashes, session histories, original ON callback after
Quit, and zero guest resets.

This does not establish the rest of the standard feature suite in the
ON-enabled image. It has not been packaged as a new calculator trial, and
the full image has not run on physical hardware. The earlier direct-input
image cleared the physical calculator's RAM after its first splash key.
Interrupt timing and the callback's first-key safety remain hardware gates.
