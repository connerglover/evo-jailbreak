---
title: Graph controls in the callback build
sidebar_position: 37
---

# Graph controls in the callback build

The FlowEVO callback image now handles held graph keys through the Evo keypad
matrix while the original FlowCE graph viewer is active. This is an emulator
result for OS 7.1.0.4421. The full callback image has not been tested on a
physical calculator.

## Reproduce

Build the [owned callback image](owned-callback-fiber-trial.md), then run:

```powershell
python demo/flowce/validate_callback_owned_fiber.py <evidence_dir>
python demo/flowce/validate_callback_graph_controls.py <evidence_dir>
```

The validator enters `x²+1` with guest keys, opens Graph from the answer row,
and saves a separate guest state at each transition. It holds Right for pan,
holds `+` for zoom, enters Trace with the first bottom action, and holds Right
again. It reads the original graph viewer's native `vx0`, `vx1`, and `tx`
variables from each saved guest state. Each guest run reported zero resets.
Normal Quit restored the SmartPad callback and released the OS allocation; the
native Archive image remained byte for byte unchanged.

| Native variable | Before | After |
| --- | ---: | ---: |
| Left graph bound, held Right | −10 | −9.4357367 |
| Graph width, held `+` | 20 | 17.6000004 |
| Trace x, held Right | 0 | 0.0626959 |

The previous callback image (commit `8545ec8`, SHA-256
`391a0e896c4670f6f66b6fa17881c183259ad216d37a532973ab694c7f0da77d`)
failed the same validator: held Right left `vx0` at −10. The new image is
SHA-256 `26dabdfb6dd073f44d5abc119016f25af174194ab718126a46b4437a9f6f5f1c`.

![Function graph before panning](evidence/flowevo-callback-graph-view.png)

![Function graph after panning](evidence/flowevo-callback-graph-pan.png)

![Function graph after zooming](evidence/flowevo-callback-graph-zoom.png)

![Trace mode after moving right](evidence/flowevo-callback-graph-trace.png)

The [compact result](../../demo/flowce/evidence/flowevo-callback-graph-controls.json)
records exact native values and screenshot hashes.

## Limits

The keypad row mapping and RTC pacing were measured only in the emulator.
Physical callback timing, display speed, held-key behavior, and safety remain
unverified. This replay covers one function and three controls; it does not
establish 1:1 CE visual or input parity for the entire graph viewer.
