# GD23 interrupted postflight

The physical GD23 writer produced a `NATIVE 42` screenshot. The following
`GDNEXT` transfer and run began, but its result screenshot was not captured
because USB failed. The original GD23 claim, stage marker, and one-use entry
lock exist. `GD23/boundary.json` does not exist. This is **unresolved**;
`NATIVE 42` alone does not prove the 256-byte block or final stage status.
Do not replay GD23 or remove its original claim and lock.

After the interrupted run, a separate read-only USB screenshot at
`.build/usb-control/gd23-passive-recovery-2026-12-30-a/current-screen.png`
showed `GDNEXT 88` (SHA-256
`9e4665af3a2de26bcf2ab9d2b45868e50736f24fdc95f0ae69f3da596a7ccd4f`).
The owner independently read the same line on the calculator. This later
screen does not replace the missing original postflight capture or the
target-block and Archive readbacks.

`python tools/reconcile_gd23_ambiguous_candidate.py` checks the saved
claim, marker, lock, event log, prewrite screenshots, writer screenshot,
physical GD22 parent, source-built GD23 package, and the two saved prewrite
exports of each of the 13 visible Archive variables. It returns
`AWAITING_READBACK` without opening a port. The pinned SHA-256 values are:

| Artifact | SHA-256 |
| --- | --- |
| GD23 claim | `bf76db4bb20785b5176c647e90029cb6bc9ea1c607a1dd5d645bac3036c0bcca` |
| Stage marker | `34b30e4278fb3453ecaa447a7bfc2f0848f52a13e578c7abf8a6294b91626ca1` |
| One-use lock | `7098ef6f0b7377a92ba6f3a6a38670c00ca16394f98056e28630ab4fff1dc801` |
| Event log | `e3923cbfc619f96a7d8c44bcb9ab0d307b4f1ddaf0ba6057281d7184f9df64f5` |
| `NATIVE 42` screenshot | `49966814effc8e5c40043f11bd593b3bfc6bd68c3b5ee6169ecfad84a7420284` |

## Required read-only follow-up

After a separate physical adapter is reviewed, it should use a new output
folder and one-use lock for this reconciliation. It must verify the pinned
device identity, empty Python RAM, and fresh exports of all 13 visible
Archive variables against the saved physical baseline. Then it should run
only the source-built `GDNEXT.py` and `GDBK23.py` probes, capturing each
screen and USB event in order, cleaning its temporary Python variable after
each. It must repeat the 13 exports and identity checks afterward. The
required result is `GDNEXT 88` and `GDBK23 44`; the GDBK23 program SHA-256
is `de13d7c13e13b9f6c3cae13f6f2b161ff506d3443802f2f060f112a62ce9df12`.
Any other value, timeout, missing screenshot, or export drift leaves the
separate reconciliation claim for manual review. No automatic writer replay
or GD24 dispatch follows from a probe result.

`python tools/validate_gd23_ambiguous_reconciliation_guest.py` exercises
the proposed read-only sequence on a disposable post-GD23 guest and refuses
timeout, wrong status, wrong block, changed exports, replay, changed saved
evidence pins, and a `--port COM4` argument. It does not prove that the
physical GD23 block was written. The current candidate has no USB backend.
The suite passed at `.build/gd23-ambiguity-guest-_h7fn6i4/summary.json`;
the physical state remained `AWAITING_READBACK`.

## Disabled USB adapter

`tools/run_gd23_reconciliation_physical_entry.py` implements the same
read-only sequence with a concrete USB backend. Its default command is status
only. The current arming state and pinned token are in
[GD23_RECONCILIATION_ARM.md](GD23_RECONCILIATION_ARM.md). It uses a new
`GD23-reconciliation` output and a separate one-use lock;
the original GD23 claim, lock, and incomplete stage folder stay in place.
The adapter writes a separate readback receipt only after source-built
screenshots, event order, identity, empty Python RAM, and all 13 baseline
exports pass. It has no writer method and does not create the original
`GD23/boundary.json`. Independent review is required before any physical USB
invocation. The disabled adapter's disposable success and refusal suite passed at
`.build/gd23-reconcile-entry-guest-iah47_zm/summary.json`; the original
claim/event/lock hashes and all fixed physical paths remained unchanged.
