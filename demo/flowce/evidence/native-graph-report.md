# FlowCE native graph demo: emulator evidence

`python demo/flowce/validate_graph_demo.py` passed on 2026-11-26 with the
supplied Evo OS 7.1.0.4421 bundle. The tested transfer file is
[`deliver/FLOWDEMO.py`](../../../deliver/FLOWDEMO.py), SHA-256
`5e335cb36aef9e00d4d744f92c59f48dc0dc7dd251b3156f3cdb534d5c0f9afb`.
Its native event callback is 1,561 bytes, fitting the current 4 KiB arena.

The validator sent four `EVAPP` modules to Archive and `FLOWDEMO.py` to RAM
through guest USB. The Python run reached the native installer, returned
`NATIVE 42`, and replaced SmartPad's launcher callback with the RAM stage.
After Python exited, opening SmartPad executed `0x200ab000: ldr r3, [pc, #172]`
and displayed the [quadratic graph](native-graph.png). The trace reached the
pinned FlowCE `mix16` body at `0x200ab2d8`; its `muls` and `ubfx`
instructions appear in the guest's nonsecure SRAM trace. The renderer uses
FlowCE's Paper theme color values converted to the Evo's RGB565 screen.

One Down event changed the stored function selector to 1 and displayed the
[cubic graph](native-cubic.png). Enter changed the cursor index from 0 to 1
and displayed a [different trace point](native-cursor.png). The three screenshots
have different SHA-256 hashes. The final Python run returned `NATIVE 95` and
restored the original SmartPad slot `0x00674390`. Every emulator phase
reported zero guest resets. Raw screenshots, states, and traces from this run
are under ignored `.build/flowce/graph-8x6fc3nq/`; a new validation run makes
a new directory.

This is evidence for a native FlowCE graphics routine and an Evo graph/input
adapter, not for FlowCE's Giac CAS, CE binary compatibility, physical execution
of `FLOWDEMO.py`, or behavior after a long power off.
