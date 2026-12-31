# Reset RAM acknowledgement route on the one-use guest

`python tools/probe_v7_e_reset_prompt_event.py` starts from the saved guest
state after the one-use `EVRST` request reset RAM. It verifies the exact source
flash hash, copies it for each trial, and never opens physical USB. Evidence:
`.build/v7-E-prompt-route-im4p9_0f/summary.json`.

With no keys for three seconds, the screen stays at **RAM Cleared / PRESS ANY
KEY**. Enter returns to Home. The Enter path writes input state at
`0x0039f65e` and reaches the OS event dispatcher at `0x00444410` with
`r0=0xe41c`. The no-key control does not write the watched input state.
The active GCFIXC selector tag remains `0x02002e0f` at `0x20140658`, the
resident SysTick counter is nonzero, and VTOR is `0x20140000` while the
acknowledgement is still shown. The guest's protected flash is unchanged in
every trial.

This confirms that the resident boot hook runs before the acknowledgement
screen, but does not identify a safe callable prompt handler. `0x00444410`
is reached from the key input/UI event path; the breakpoint alone does not
establish that an Archive SysTick interrupt may call it. The current one-use
request therefore cannot promise an unattended return to Home or automatic
resumption of a Python controller, which Reset RAM deletes.

The next experiment is to trace the `0xe41c` event through the prompt's
listener in thread context, then create a disposable late boot callback that
posts an equivalent event only after that listener is registered. It must
prove one Home transition, no reset loop, `EVRST` replay refusal, and exact
Archive and signed-image retention before any hardware package is built.
