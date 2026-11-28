---
title: First-key matrix IRQ mask diagnostic
sidebar_position: 54
---

# First-key matrix IRQ mask diagnostic

The physical FlowEVO full-image trial on Evo OS 7.1.0.4421 displayed the
splash and then cleared RAM when **5** was pressed. Three reduced-image
checkpoints did the same. The emulator instead reached the editor. Its
firmware trace entered matrix IRQ 13 during the key hold, but the emulator's
matrix timing is not physically measured. This diagnostic asks whether the
ported direct keypad reader depends on IRQ 13 **in the emulator**.

It loads the saved splash state for the exact
[FLOWRUN image](hardware-full-image-launch-trial.md), verified by SHA-256.
Both cases hold 5 for 50 ms, release it, and run the same cycle budget. In
the intervention case only, the diagnostic clears the emulated NVIC enable
bit for IRQ 13 before the hold and restores it immediately after release.
The source state has IRQ 13 enabled and inactive. No native image byte,
calculator OS, or guest application code is changed.

| Case | IRQ 13 during key hold | Pending after hold | Result |
| --- | --- | --- | --- |
| Control | Enabled | No | Reviewed editor pixel hash; zero AIRCR resets |
| Intervention | Disabled, then restored | Yes | Same editor pixel hash; zero AIRCR resets |

The pending bit in the intervention case means the OS may service the
interrupt after it is re-enabled. The result shows only that the direct
reader reaches the editor without IRQ 13 executing **during that hold** in
this emulator run. It does not show that masking the IRQ is safe for the
whole app, that the physical keypad rows behave identically, or that the
hardware RAM reset is caused by IRQ 13. No physical test or installable
variant was made.

## Reproduce

From the repository root, using the OS-owned guest run that matches the
FLOWRUN manifest:

```powershell
python demo/flowce/validate_key_irq_mask.py `
  .build/flowce/giac-guest-<matching-run-id>
```

The validator builds the [IRQ replay tool](../../src/bin/probe_key_irq_mask.rs),
checks the full-image hash, copies the source flash for independent cases,
runs both saved-state replays, and verifies the RGB pixel hash against the
reviewed editor. Its output is in `.build/flowce/key-irq-mask/`. The committed
[result](../../demo/flowce/evidence/flowevo-key-irq-mask.json) and two short
logs record the control and intervention. A reproducible build of the source
state is described in the [XIP scanner trial](xip-scanner-trial.md); set its
heap trial to 200000 and use the image matching the FLOWRUN manifest.
