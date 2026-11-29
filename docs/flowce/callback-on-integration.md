---
title: ON cancellation with steps and forms
sidebar_position: 69
---

# ON-enabled callback integration

One **ON-enabled full FlowEVO image** now passes the timed cancellation,
worked-step, answer-form, and standard callback package replays together in
the emulator on OS 7.1.0.4421. Its native image SHA-256 is
`1647e57341b82b63e10390d4b817dba3595e279b5d2ab8f30b0b42eba05d52a0`.
The [separate diagnostic kit](../../deliver/FLOWCBON/manifest.json) uses this
image. The original `deliver/FLOWCB` kit remains the non-ON build.

The [current ON replay record](../../demo/flowce/evidence/flowevo-callback-on-package.json)
observed one ON press during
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

The first ON-enabled image tested here was built before the Evo probability
Tests-card repair. Its Z interval replay requested a guest RAM reset. Rebuilding
from the repaired source produced the image above; its nine-card probability
replay and all **32** callback validation commands passed. The packager then
checked the exact image, Archive carrier, scanner, and every required suite.
The carrier SHA-256 is
`a4ec8a8d1c6a818efae8221bf369fcc2a2156ba580eef48060ff290536fd1477`;
the scanner SHA-256 is
`34aafc1f4bd598265fb5d914ce9793f99123dd09ceb398d140722e418a8b25a3`.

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

For the full package gate, run every callback validator in the
[standard build guide](hardware-callback-full-image-trial.md#rebuild-and-validate)
against `$run`, using `--no-publish` on the expanded steps and answer-form
commands. Then run:

```powershell
python demo/flowce/validate_callback_on_cancel.py $run
python demo/flowce/validate_callback_on_integration.py $run
python demo/flowce/package_callback_trial.py $run --output deliver/FLOWCBON
```

This package is still **diagnostic only**. The standard suite samples many
features, but does not establish 1:1 coverage of every upstream behavior.
The full ON-enabled image has not run on physical hardware. The earlier
direct-input image cleared the physical calculator's RAM after its first
splash key. Interrupt timing and the callback's first-key safety remain
hardware gates.
