# GCFIXE follow-up reset handoff

`tools/validate_v7_physical_e_reset_handoff.py` starts from the saved
E-bound GCFIXC guest flash at
`.build/guest-resident-bundle-8xjxqkej/working.flash`. Its SHA-256 is
`b1c2b636ac4345fe2a341b71b7e4bf296c9895653e781865946902de0cf33ed6`.
The test builds a native reset request that fingerprints the active GCFIXC
record and EVCKPA Archive checkpoint before calling the OS deferred Reset RAM
status writer at Thumb `0x00118725` with status `12`.

On disposable emulator flash, the guarded request cleared the RAM Python
program and caused one system reset. The original 13 user Archive records,
all other Archive bytes, and signed images remained unchanged. A damaged
checkpoint returned `NATIVE 47` with no reset or protected flash write.
This is a refusal control; an actual power interruption was not simulated.

After three seconds with **no keys**, the screen still said **RAM Cleared** and
**PRESS ANY KEY**. Pressing Enter returned to the exact Home screen. A separate
native control requested a direct system reset through AIRCR after the same
guards. It also removed the RAM program and reached the same prompt, with no
automatic Home return. Evidence:
`.build/v7-E-reset-handoff-ex_lf_sk/summary.json` and its screenshots.

This narrows the handoff problem: a durable checkpoint and reset request can
survive the RAM clear on the guest, but neither tested reset path dismisses
the OS acknowledgement screen without a key. The earlier secure-fault trace
in `docs/ONE_CLICK_INSTALLER.md` also rules out simply running through the
clear from relocated RAM or restoring VTOR alone.

The next emulator experiment should trace the OS transition from **RAM
Cleared** to Home after Enter, then test a one-shot, Archive-resident boot
callback that invokes that transition only when the EVCKPA checkpoint says
the install is complete. It must run after RAM initialization, avoid a loop,
preserve all active Archive hashes and signed bytes, and have a damaged
checkpoint refusal case. No physical reset hook should be tried from these
results. The GCFIXE predecessor completion is still host-constructed, and
the E install still uses 44 host-driven stages, so this does not complete a
one-click installer.
