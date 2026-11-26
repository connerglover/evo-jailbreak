# SmartPad entry callback hook, emulator evidence

`python tools/validate_smartpad_hook.py` reproduced this with the supplied
TI-84 Evo OS 7.1.0.4421 bundle. `SPHOOK.py` was transferred through guest USB
and run with guest keys. The transferred 1,942-byte file has SHA-256
`81c1500978eb8c109ff447baf30168425c32b08c7a28943eb09641dd88589a55`;
its native Thumb payload is 168 bytes, SHA-256
`9f401cc35675647a3be59903ee7f1de31c5c552076e772db2f3493d7aaf6b324`.

1. First run from Python: `NATIVE 42`, SmartPad slot `0x200a75e0` changed
   from `0x00674390` to the guarded SRAM record at `0x2009c7a0`.
2. Quit Python: `resets: 0`; slot and marker buffer remained in RAM.
3. Select SmartPad from the home grid: guest nonsecure CPU trace:

   ```text
   1576003751 N 2009c780: movs r0, #91
   1576003752 N 2009c782: ldr r2, [pc, #8]
   1576003753 N 2009c784: str r0, [r2]
   1576003754 N 2009c786: ldr r3, [pc, #8]
   1576003755 N 2009c788: bx r3
   ```

   The callback stored 91 at `0x2009c798` and branched to the original
   SmartPad first callback. The [SmartPad screen](smartpad-hook-screen.png)
   appeared normally, with no reset.
4. Press the softkey under **QUIT**, open Python, and run `SPHOOK` again:
   [`NATIVE 91`](smartpad-hook-cleanup.png). The program restored the
   SmartPad slot to `0x00674390` and cleared the marker.

This proves native Thumb instructions ran through the guest's SmartPad
home-tile dispatch path in the emulator. The owner subsequently reported the
same two outputs and normal SmartPad entry and quit on physical OS 7.1.0.4421;
the [separate hardware report](hardware-smartpad-report.md) records the scope
of that evidence. Neither test establishes a full third-party native shell.
