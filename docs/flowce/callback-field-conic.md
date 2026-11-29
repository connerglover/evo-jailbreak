---
title: Slope fields and conics in the callback build
sidebar_position: 42
---

# Slope fields and conics in the callback build

The full FlowEVO callback image reaches the original FlowCE slope-field
and implicit-conic graph paths through TI-84 Evo guest keys. This is an
emulator result for OS 7.1.0.4421; the full callback image remains untested
on physical hardware.

## Reproduce

Build the [owned callback image](owned-callback-fiber-trial.md), then run:

```powershell
python demo/flowce/validate_callback_field_conic.py <evidence_dir>
```

The replay selects the original graph templates and enters `plotfield(x)`
and `plot(x²+y²=4,x)`. The field reports 165 native slope segments. The
implicit conic reports two native functions and draws a circle with 1,090
blue pixels inside x=81…238, y=38…194. The plotted pixels of both screens
exactly match the earlier direct-mode reference images after excluding the
changing OS status icon. Neither route adds an unresolved native service
call. Both return through normal Quit, release their OS allocation, restore
SmartPad, and report zero guest resets.

![Slope field](evidence/flowevo-callback-slope-field.png)

![Implicit conic](evidence/flowevo-callback-implicit-conic.png)

The [compact result](../../demo/flowce/evidence/flowevo-callback-field-conic.json)
records native counts, pixel hashes, image identity, and cleanup.

## Alpha-token finding

The earlier callback image translated Evo's completed Alpha+1 token
`0xe818` into uppercase `Y`. That made the entered equation
`x²+Y²=4`, which FlowCE rejected as a graph. The pinned CE keyboard source
produces lowercase letters after its first Alpha press. The callback
adapter now translates Evo A–Z tokens to lowercase; the same guest input
enters `x²+y²=4` and draws the conic. This mapping is supported by the
saved guest event and the pinned FlowCE source, but its physical behavior
and an uppercase-entry route remain unverified.

## Limits

These are one field and one implicit conic. Other field equations,
conics, numerical edge cases, CE visual parity, and physical timing remain
unverified.
