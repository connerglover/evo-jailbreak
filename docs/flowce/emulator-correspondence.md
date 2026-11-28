---
title: Emulator and calculator correspondence
sidebar_position: 44
---

# Emulator and calculator correspondence

This log pairs the FlowEVO emulator checks with observations on Conner's
TI-84 Evo running OS 7.1.0.4421. A matching screen report supports that
particular path; it does not prove internal timing or electrical behavior.

| Path | Physical evidence | Emulator evidence | Current conclusion |
| --- | --- | --- | --- |
| OS-owned 431,044-byte allocation | Owner reported `NATIVE 42`, usual SmartPad, `NATIVE 91`, usual SmartPad in the [bounded test](hardware-owned-arena-431k-probe.md) | The same kit's guest callback checked allocation, sampled words, release, and slot cleanup | Agreement for one short allocation cycle; long-lived full-image memory use is open |
| Current 431,576-byte allocation | No physical result yet; this is the corrected-key image's current OS request | The [new bounded kit](hardware-owned-arena-431576-probe.md) passed guest USB delivery, firmware allocation/release trace, three checked words, and SmartPad restoration | Exact current size passes a short emulator callback; the earlier 431,044-byte physical result does not cover it |
| 2 MB Archive module | TI Connect Evo called the module invalid; owner then transferred it with WebTILP without a warning and ran the [alignment checker](hardware-xip-alignment-probe.md), which returned `NATIVE 40` | Guest USB replay accepted the module and returned `NATIVE 40`; missing-module control returned `NATIVE 1` | Physical and emulator readback agree through the native signature and FNV check; TI Connect Evo's rejection is a host-tool difference to investigate |
| Full-image address alignment | Owner reported `NATIVE 40` and usual SmartPad from the [read-only calculator check](hardware-xip-alignment-probe.md) | Guest USB replay returned `NATIVE 40` for the original module and `NATIVE 41` after a one-byte shift | Both checks found a matching image at address mod 4 = 0; full-image execution remains open |
| Full-image launch and first key | Owner reported `NATIVE 42`, FlowEVO splash, then a black screen and `RAM Cleared` after pressing 5 in the [physical trial](hardware-full-image-launch-trial.md); an earlier cos press was recalled with the same result | The exact deliverable installed from fresh guest USB, traced native `main1`, showed the splash, accepted Enter into the editor, and normally quit. Separate cos and 5 replays reached the editor with zero guest resets. The 5-key replay entered firmware matrix IRQ 13 twelve times, ON IRQ 0 zero times, and kept the same category 0 descriptor header and data address across the key | Native image entry and splash agree; the first-key transition diverges despite the emulator executing the matrix interrupt path. The emulator's 1 ms scan period and physical allocation movement are unmeasured, and it currently misses the reset cause |
| Matrix IRQ 13 during first key | No physical interrupt-mask test; the first key still clears RAM in the full-image trial | [Saved-state diagnostic](key-irq-mask-diagnostic.md) masked IRQ 13 for the 50 ms key hold, restored it on release, and reached the same editor pixels as the unmasked control. The IRQ was pending at release | Direct polling does not require an IRQ 13 handler during the key hold in this replay. This neither identifies nor fixes the hardware reset |
| Splash exit isolation | Owner reported `NATIVE 42`, splash, then `RAM Cleared` after 5 in the [controlled variant](hardware-splash-exit-isolation.md); normal Home returned | The four-byte patch skipped the native `focus_splash_exit` call, accepted 5, reached the editor, and normally quit; the unpatched control entered that call | The call alone does not explain the reset. The emulator still misses the physical failure |
| Post-splash cleanup checkpoint | Owner reported another RAM reset on the [FLOWEND checkpoint](hardware-post-splash-checkpoint.md), then on the narrower [KEYRUN checkpoint](hardware-key-return-checkpoint.md) | The emulator branched after `restore_session` to the normal `main1` epilogue, released its OS allocation, and reopened usual SmartPad with zero resets | Skipping editor startup and then most post-key session work did not prevent the hardware failure. The emulator still misses that path |
| No-key early return | Not yet run on hardware; the previous KEYRUN image cleared RAM after a physical key | [Checkpoint replay](hardware-no-key-checkpoint.md) replaced the splash `GetKey` call with two NOPs, traced the existing early return, released the OS allocation, and reopened usual SmartPad without a post-launch key | A later physical result can distinguish the key wait, interrupt, or elapsed wait time from work that runs before and after it; the emulator result does not prove calculator safety |
| ON-hook bypass with first key | Not yet run on hardware; KEYRUN reset RAM after pressing 5 | [NOIRUN replay](hardware-no-on-hook-checkpoint.md) leaves the firmware ON callback at `0x0015f121`, keeps the first-key wait, accepts 5 and returns normally; the unchanged KEYRUN control instead replaces the callback during its splash. Both emulator variants show zero resets | A physical comparison can test whether this separate hook contributes to the reset. The earlier emulator 5-key replay counted no ON IRQ 0 entries, so this is an isolation experiment, not a demonstrated cause |
| Matrix IRQ 13 masked during direct input | Not yet run on hardware | [Packaged full-image trial](hardware-irq13-mask-trial.md) transferred by fresh guest USB and traced native `main1()`. IRQ 13 was enabled at Home, disabled at splash and after key 5, then restored on normal Quit. The control and masked editor pixels matched; ON cancellation and Archive recovery still passed | This isolates an interrupt interaction in the emulator. A calculator result is needed before treating IRQ 13 as a cause or the mask as a hardware-safe fix |
| Direct OS matrix import | No physical full-image matrix test; the first key still clears RAM in prior full-image trials | The [read-only native Archive bridge](xip-native-os-matrix-trial.md) imported OS-created A–I records, 1×1 through 10×10 shapes, and a replaced record through the original File menu after guest USB delivery. Giac evaluated the checked matrices except E, whose `=>e` expression yielded `undef`. Negative `1.5` became `-3/2` after correcting the ARM number-format bridge. Fresh boots reimported the records; replay stages recorded zero guest resets | The supplied firmware and emulator support this Archive layout and UI path. CE behavior for E, physical Archive layout, first-key safety, deletion/compaction, and writes back to OS variables remain unproven |
| Loading-screen cold boot | Owner reported SmartPad hook and theme gone, while `EV2CODE` and `EV2DATA` stayed in Archive | [Fresh emulator boot](phase-7.md#fresh-boot-emulator-recovery) cleared RAM hook/theme and retained Archive carriers | Agreement on these visible states; elapsed-off-time threshold is not modeled or measured |
| Answer TRACE | No physical test of the full image | [Current XIP replay](xip-answer-forms-trial.md) cycles `1/2` to `0.5` and traces native `console_cycle_form`; older fixed-RAM image reset | Emulator result only; a hardware check awaits a safe full-image installer |

The sibling emulator documents a separate USB difference in
`docs/hardware/usb.md`: an isolated long transfer GET survives on hardware by
a prior report but fails in emulation. It is a GET request, distinct from the
successful FlowEVO module upload. Its guest ACK capture is still needed
before changing the USB model.

An earlier FlowEVO `--unmapped-out` run listed 11 distinct addresses. Guest
firmware read Arm's
[`ITM_TCR` at `0xE0000E80`](https://developer.arm.com/community/arm-community-blogs/b/tools-software-ides-blog/posts/trace-cortex-m-software-with-the-instruction-trace-macrocell-itm)
133 times. The sibling emulator now recognizes a disabled-trace read of zero;
a fresh OS boot from the same provisioned flash listed 10 unmapped addresses
and zero resets. Writes are still logged as unsupported. All 17 CPU library
tests and the FlowEVO answer-form replay passed. This improves the model's
diagnostics but does not establish the physical unit's ITM configuration.
