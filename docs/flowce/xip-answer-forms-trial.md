---
title: Answer form cycling through TRACE
sidebar_position: 43
---

# Answer form cycling through TRACE

The TI-84 Evo TRACE key produces raw code `0xe680` in the current guest input
adapter. That adapter maps it to FlowCE `KEY_CTRL_F4`. In the pinned standard
FlowCE source, F4 on a displayed result calls `console_cycle_form()` when
`WITH_EQW` is enabled. On a graph, FlowCE uses F4 for the table. TRACE from an
answer is therefore an answer-form action, not a shortcut into graphing.

The [repeatable validator](../../demo/flowce/validate_xip_answer_forms.py)
started the current 200 KB-heap, OS-owned XIP emulator image, entered `1/2`
through the calculator keys, and pressed physical TRACE. The reviewed screens
show the [exact fraction](evidence/flowevo-answer-forms-exact.png) changing to
[decimal `0.5`](evidence/flowevo-answer-forms-decimal.png). The guest key-return
counter increased once, unmapped-key and placeholder-call counters stayed
unchanged, and the emulator reported zero resets. A [native instruction
trace](../../demo/flowce/evidence/flowevo-answer-forms-native-trace.log) records
execution at relocated `console_cycle_form` entry `0x00e4cb4c`. Normal Quit
then restored usual SmartPad and released the OS-owned allocation. The
[machine-readable result](../../demo/flowce/evidence/flowevo-answer-forms.json)
pins the image and screenshot hashes.

From the repository root, after building the OS-owned XIP image and obtaining
the matching `main-direct-third.state`/`.flash` files:

```powershell
python demo/flowce/validate_xip_answer_forms.py `
  .build/flowce/giac-guest-<run-id>
```

An earlier [fixed-RAM diagnostic](main-direct-diagnostic.md) reset the
emulator when TRACE was pressed from a symbolic answer. That observation is
historical and its cause remains undetermined. The current OS-owned image did
not reproduce the reset for numeric or symbolic answers; the `1/2` case above
also proves the intended visible form change. This does not establish that
the full image or its direct key polling works on a physical calculator.
