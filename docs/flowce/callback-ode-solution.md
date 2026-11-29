---
title: ODE solutions in the callback build
sidebar_position: 43
---

# ODE solutions in the callback build

The full FlowEVO callback image runs the original FlowCE ODE solution path
through TI-84 Evo guest keys. This is an emulator result for OS 7.1.0.4421;
the full callback image has not run on physical hardware.

## Reproduce

Build the [owned callback image](owned-callback-fiber-trial.md), then run:

```powershell
python demo/flowce/validate_callback_ode_solution.py <evidence_dir>
```

The replay selects the original `plotode(x)` template, opens Graph → Points
→ Solution through a point, and enters `(0,0)`. The initial graph contains
165 native slope segments and no solution. The next guest key enters
FlowCE's native `solve_ode(int)` routine at `0x00e3560c` in the tested
image; the [instruction trace](../../demo/flowce/evidence/flowevo-callback-ode-native-trace.log)
records its Thumb instructions. The resulting native graph has one solution
through `(0,0)`, and its plotted pixels match the earlier direct-mode
reference outside the changing OS status icon. Normal Quit releases the OS
allocation and restores SmartPad. Every guest stage reports zero resets,
and the unresolved-service count stays at one.

![ODE solution over the slope field](evidence/flowevo-callback-ode-solution.png)

The [compact result](../../demo/flowce/evidence/flowevo-callback-ode-solution.json)
records the image identity, entry address, native field and solution state,
pixel hash, and cleanup.

## Limits

This covers one field and one initial point. Other differential equations,
initial values, numerical tolerances, CE visual parity, and physical
behavior remain unverified. The entry address is specific to this build;
the validator resolves it from the linked ELF and recorded Archive address.
