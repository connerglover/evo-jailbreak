# Transferable Reset RAM prompt hook: guest result

`python tools/validate_v7_prompt_queue_hook_guest.py` starts from the pinned
OS 7.1.0.4421 E/C flash fixture. It builds a 6,400-byte `GCFIXC` replacement,
transfers its guarded Archive stages through guest USB/Python, and invokes the
one-use `RSTONCE` request. The hook checks the registered UI listener, input
queue, active Archive record, consumed `EVRST` marker, and a rendered green
pixel in the OS **RAM Cleared** prompt before queueing Enter.

The completed disposable guest run is
`.build/v7-prompt-hook-install-tocdwyr5/summary.json`:

- All 25 non-erased stages returned `NATIVE 42`. Stage 26 retires the old
  `GCFIXC` before stage 27 activates the new one. A prior activation-first
  trial left two active records and guest USB returned `Remote("BZ")` on the
  next transfer. That failed flash is preserved at
  `.build/v7-prompt-hook-install-thoxu2tt/working.flash`.
- The native request caused exactly one Reset RAM. With no subsequent key
  input, the screen reached the Home grid (`a9e46f...82c1`). Replaying the
  request returned `NATIVE 49` and caused no reset. An ordinary cold boot
  also reached the Home grid with zero resets.
- The signed image region and all 13 user Archive records retained their
  hashes through installation and the reset.

`validate_resident_gc_final_gc.py` then passed GarbageCollect, the Apps list
before and after compaction, and cold Home from this fixture. Evidence:
`.build/resident-gc-final-gc-9flg80lx/summary.json`. All 21 active Archive
record hashes and signed bytes were retained. An OS menu Reset RAM after GC
caused one reset and reached Home without a key; its disposable flash is in
`.build/prompt-queue-hook-gc-reset/`. The pinned repeatable check is
`python tools/validate_v7_prompt_queue_gc_reset_guest.py`; its cold follow-up
also reached Home with zero resets and unchanged active records. Evidence:
`.build/v7-prompt-gc-reset-m7sknias/summary.json`.

Two guest failures shaped the guards. The first helper queued Enter during
ordinary cold startup and left the Calculator screen; its evidence is under
`.build/v7-prompt-hook-install-usvp52ni/` and
`.build/prompt-guard-diff/`. Waiting for the rendered prompt pixel removed
that false positive in the later cold control. The next version called the
old XIP helper address during GC after Archive moved; it took a NOCP fault
and reset. That fixture is `.build/v7-prompt-hook-install-zkz8q8m5/`, with
the GC failure in `.build/resident-gc-final-gc-foe9zp_o/`. The current tick
checks that the helper's first byte is present before calling it and fits
the existing 640-byte copied slot.

This is **emulator evidence only**. The framebuffer address/color and helper
lifetime have not been verified on hardware. The hook dismisses later Reset
RAM prompts too while `EVRST` remains consumed; a durable completion state
and archived-controller auto-resume are not implemented. Do not transfer this
candidate to a calculator as an installer package.

## Completion experiments

The existing icon provider is invoked before the Reset RAM prompt is
acknowledged. A guarded attempt to write a completed marker from that Home
callback reached Home but left `EVRST` at ASCII `0`, so it did not solve the
later-reset problem. Its disposable fixture is
`.build/v7-prompt-hook-install-1ulegd32/`; the rejected source diff is in
`.build/provider-completion-failed.patch`.

A second, two-block extension attempted to clear another `EVRST` bit through
the OS flash writer from the SysTick prompt helper, before queueing Enter.
All guarded install stages returned `NATIVE 42`, and an interrupted marker
control cold-booted without changing flash. The actual Reset RAM then stayed
at **RAM Cleared / PRESS ANY KEY** through 800 million further cycles. Its
marker word remained `0x20203020` (ASCII `0`), while the guest PC advanced
from `0x0010a574` to `0x0010a600` inside the OS path. Signed bytes were
unchanged. Evidence is preserved at
`.build/v7-prompt-hook-install-6vjzt08e/`; the rejected source diff is
`.build/isr-completion-failed.patch`. The validated one-block hook was
restored in source. A completed marker needs a safe callback after the
prompt transition in thread context. The current `GCFIXC` selector reports
checkpoint `0x02002e0f` in RAM, but its controller marker remains zero at
Home; the archived controller does not run automatically.

The frequently invoked Home hover routine is also unsuitable as that
callback. A guest breakpoint at RAM `0x20140540` after Home observed SCB ICSR
`0x0000080f`: active exception 15, SysTick. Its read-only trace is in
`.build/prompt-draw-thread/`. The next experiment must identify an OS queued
work or UI-thread callback that runs after the prompt is dismissed, then
verify a single marker completion and archived-controller invocation there.

A RAM-only wrapper trial also ruled out replacing the visible prompt listener
pointer. `tools/probe_v7_prompt_ui_listener_wrapper_guest.py` patches a
disposable descriptor and wrapper in guest RAM, presses Enter, and watches the
listener pointer. The screen reaches Home, but the wrapper counter stays zero:
the OS restores the static flash descriptor at `0x200a846c` from
`0x20140f00` to `0x00555884` at PC `0x00449d84` before dispatch. The
dispatcher calls the original callback at `0x00481739` from that flash
descriptor. Both control runs left persistent flash byte-for-byte unchanged.
Evidence: `.build/v7-prompt-ui-wrapper-x5glxxo8/summary.json`. This does not
rule out a supported registration API or another UI-thread callback; it
rules out this transient pointer replacement as a completion hook.

A separate read-only dispatcher trace (`tools/probe_v7_prompt_dispatch_calls_guest.py`)
observed five calls at `0x004482c4` while Enter advanced the prompt. All had
SCB ICSR active exception `0`, including three calls using the static prompt
descriptor `0x00555884`; the other descriptors were `0x00555bb4` and
`0x005564c4`. The copied guest flash matched its input byte-for-byte.
Evidence: `.build/v7-dispatch-calls-v0qirsyd/summary.json`. This confirms a
thread-context dispatch exists, but no custom callback registration or safe
way to invoke the archived controller through it has been established.

An alternate thread-context handoff may be a normal OS App launch after Home.
The existing ISR-safe queue already posts Enter to dismiss the prompt, so
the next research step is to post guarded Home navigation to a dedicated
installer App. A read-only guest dispatch probe found distinct Home key
tokens: Down `0xe005` and Enter `0xe41c`; both left persistent flash
unchanged (`tools/probe_v7_home_key_events_guest.py`, evidence
`.build/v7-home-events-ekl971wv/summary.json`). These tokens alone are not
complete queue messages. Automatic navigation, a thread-context App entry,
one-use completion write, and controller resume have not been validated.

`tools/probe_v7_home_queue_injection_guest.py` now demonstrates the bounded
navigation mechanism in a disposable **RAM-patched** guest. Starting from the
saved Home state after the single Reset RAM, a 144-byte chained SysTick probe
posts four Down events and one Enter through the OS queue, then sets a one-shot
RAM flag. With no user key input, EvoColor opens to the expected screen. A
second 300-million-cycle run stays on that screen with the flag still set;
the cumulative reset count remains one and persistent flash matches the input
byte-for-byte. Evidence: `.build/v7-home-queue-yvbt7uwu/summary.json`.
This establishes a foreground App launch path after Home, not an archived
controller resume. The probe is injected into guest RAM only and has no
durable completion marker, interrupted-state handling, or dedicated installer
App. It must not be treated as a transferable or hardware-ready hook.

## Foreground completion carrier

`payload/reset_prompt_complete_evop_guest.c` is a dedicated emulator-only
EVOP/1 carrier. It runs from the existing fifth-row shared App tile, scans
active Archive headers for one `EVRST` and one `GCFIXC`, verifies their
adjacency, the exact marker data shape and the 6,400-byte hook hash, and
requires thread context. It then changes the consumed marker's ASCII `0` to
a space using the OS flash writer. This clears one flash bit and leaves the
record active. A completed marker is accepted without another write; an
altered marker is rejected.

`python tools/validate_v7_prompt_completion_evop_guest.py` built and sent
that carrier over **guest USB only**. First foreground launch changed exactly
one byte at `0x00faa2c5`; a damaged-marker control wrote nothing. Cold
relaunch was idempotent. GarbageCollect moved the marker byte to
`0x00fafb49`, preserved all active record hashes and signed bytes, and a
post-GC relaunch found it without writing. A later OS Reset RAM stopped at
the ordinary **RAM Cleared / PRESS ANY KEY** prompt until the guest supplied
Enter. The original first 13 active Archive record hashes remained present.
The Archive scan rejects oversized lengths before alignment can wrap.
The full lifecycle was rerun after that guard change. Evidence:
`.build/v7-prompt-completion-rulmtu_g/summary.json`.

The carrier was opened with emulator keys in this lifecycle test. The
RAM-only no-key queue proof above does not establish a transferable guarded
launch or the archived installer's full stage resume. This research carrier
is not a physical installer artifact.
