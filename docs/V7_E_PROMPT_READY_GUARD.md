# Reset prompt readiness guard (disposable guest)

`payload/reset_prompt_queue_guard.S` is a 232-byte source-built SysTick
wrapper for OS 7.1.0.4421. It checks an unconsumed RAM one-shot flag, absence
of a built Home grid, the observed UI callback descriptor and listener,
the OS input queue's live object type, and the active adjacent `GCFIXC` and
consumed `EVRST` Archive records before posting Enter through the ISR-safe OS
queue entry. It chains the original SysTick vector in all cases.

`python tools/validate_v7_e_prompt_ready_guard_guest.py` installed that code
in **disposable emulator RAM**, then checked these branches:

| Condition | Result |
| --- | --- |
| Post-reset prompt, valid queue and consumed marker | Home without a key; one total reset. |
| UI callback descriptor absent | Prompt retained; no enqueue. |
| Input queue absent | Prompt retained; no enqueue. |
| Marker still unconsumed before Reset RAM | No enqueue or reset. |
| Marker consumed, just before the OS clears RAM | OS RAM clearer reached before any enqueue. |

The Archive and signed-image region stayed byte-for-byte unchanged in every
case. This validates the readiness logic against the saved guest states and
the early interruption boundary. It does not install the guard from Archive,
prove arbitrary boot timings, launch an archived controller, or test hardware.

The current `GCFIXC` tick payload occupies 620 of its 640-byte slot. A tick
trampoline to an appended helper compiled to exactly 640 bytes; the guard
fits in a proposed 256-byte record extension. A guarded replacement record
and its staged transfer still need implementation and validation before this
can become a calculator installer.
