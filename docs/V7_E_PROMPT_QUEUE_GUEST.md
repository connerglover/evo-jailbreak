# Automatic Reset RAM acknowledgement: guest proof

`python tools/validate_v7_e_prompt_queue_guest.py` starts from the pinned
OS 7.1.0.4421 guest state after the guarded `EVRST` reset. The persistent
one-use marker is already consumed. This experiment patches **only disposable
guest RAM**: a SysTick vector wrapper, its one-shot flag, and a captured
44-byte Enter message. It uses no emulator key input for the positive case,
does not edit the emulator checkout, and never opens the physical USB port.

Read-only tracing of a genuine guest Enter press found the OS interrupt route:
the key ISR assembles a 44-byte message and calls `0x0010a530`, which posts to
the input task's OS queue. The message's key field is `9`. The input task
later calls `0x00444410` with event token `0xe41c`; the UI listener at
`0x00481738` receives that token. This route schedules the listener in the
input/UI task, unlike the earlier direct dispatcher call from SysTick.

The guest wrapper checks a RAM one-shot flag, marks it used, posts the captured
message through Thumb `0x0010a531`, and chains the original SysTick vector.
The branch/control results were:

| Guest case | After three seconds with no key input | Reset count |
| --- | --- | --- |
| Chain original vector only | RAM Cleared / PRESS ANY KEY | 1 |
| Queue Enter once, then chain | Home | 1 |

The queued case reached the actual listener with `r0` pointing to a message
containing `0xe41c`, stack pointer `0x2009a7d0`, and return address
`0x0044833b`. Those match a genuine Enter press. Home remained visible during
another three-second idle interval, with no second reset. The whole Archive
and signed-image region was byte-for-byte unchanged; the consumed `EVRST`
marker stayed consumed. The earlier one-use validator separately establishes
that replay returns `NATIVE 49` without another reset.

This proves an autonomous **prompt-to-Home handoff in a disposable emulator
state**. The event wrapper was installed by debugger RAM patch, so it is not a
transferable calculator package. The hard-coded message came from this OS
build, and its interrupt-safe behavior on hardware has not been tested. A
resident package must install the wrapper at boot after the prompt's input
queue exists, guard it against replay or partial installation, and then
resume the archived installer controller. Those steps remain open.
