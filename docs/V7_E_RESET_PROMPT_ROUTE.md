# Reset RAM acknowledgement route on the one-use guest

`python tools/probe_v7_e_reset_prompt_event.py` starts from the saved guest
state after the one-use `EVRST` request reset RAM. It verifies the exact source
flash hash, copies it for each trial, and never opens physical USB. Evidence:
`.build/v7-E-prompt-route-ydrrrdq_/summary.json`.

With no keys for three seconds, the screen stays at **RAM Cleared / PRESS ANY
KEY**. Enter returns to Home. The Enter path writes input state at
`0x0039f65e` and reaches the OS event dispatcher at `0x00444410` with
`r0=0xe41c`. The event then reaches a UI listener at `0x00481738`; its
message contains the same token at offset four. The no-key controls reach
neither the watched input write nor this listener.
The active GCFIXC selector tag remains `0x02002e0f` at `0x20140658`, the
resident SysTick counter is nonzero, and VTOR is `0x20140000` while the
acknowledgement is still shown. The guest's protected flash is unchanged in
every trial.

This confirms that the resident boot hook runs before the acknowledgement
screen, and identifies the Enter listener route. It does not identify a safe
way to invoke the route from the resident hook.

`python tools/validate_v7_e_prompt_systick_event_guest.py` tests three
temporary RAM vector wrappers on that same consumed-marker guest. The
chain-only wrapper preserved the prompt with one total reset. A wrapper
calling OS input helper `0x0039f0a5` also left one total reset and the prompt;
that helper did not reach the event dispatcher. A wrapper directly calling
`0x00444411` with token `0xe41c` reached the dispatcher but caused a **second
system reset**, then returned to the prompt. All three left protected flash
unchanged. The assembler placed each original-vector literal correctly, and
the chain-only control isolates the effect of the direct call. Evidence:
`.build/v7-E-prompt-isr-e3qevhcg/summary.json`.

The OS input/UI event route is therefore not safe to call directly from this
SysTick context. These are debugger RAM patches, not guest-installed hooks or
hardware evidence. The current one-use request cannot promise an unattended
return to Home or automatic resumption of a Python controller, which Reset
RAM deletes.

`python tools/probe_v7_e_prompt_thread_context_guest.py` then compared the
actual Enter dispatcher with the waiting prompt. Both are in Thread mode
(`IPSR=0`), but the waiting stack pointer is `0x2003a428` and the real Enter
dispatcher uses `0x2009aa90`. The no-key guest executed no input-task
instructions in a bounded five-million-cycle trace. A debugger-forced call
from the idle Thread-mode stack reached neither listener `0x00481738` nor
Home; it left the prompt, consumed marker, and protected flash intact with
one total reset. Evidence:
`.build/v7-E-prompt-context-h4t5bxa7/summary.json`. This negative control
does not emulate an OS-scheduled input task. The emulator's keypad row
registers are read-only to guest writes, so a RAM hook cannot create a
hardware key press by writing the keypad matrix.

The next experiment needs an OS-supported way to wake the keypad/UI task
with a queued event, or a proven callback that runs in that task after the
prompt listener is registered. It must
prove one Home transition, no reset loop, `EVRST` replay refusal, and exact
Archive and signed-image retention before any hardware package is built.
