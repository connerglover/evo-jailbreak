# Pending first-Home GarbageCollect boundary

`tools/validate_first_home_pending_gc_refusal.py` uses the host-seeded OS
7.1.0.4421 first-Home three-stage fixture. The emulator debugger changes only
RAM to defer one callback, creating a paired Home state with journal progress 1.
The test then invokes the calculator OS `GarbageCollect` command, cold boots
from the compacted flash, and checks the first-Home callback's result.

Both the normal progress-1 journal and a torn stage-1 token passed. The OS
finished compaction with no reset, preserved every active Archive record's
complete hash and the signed images, and moved the journal. On the next cold
boot, the old fixed-address controller returned refusal marker `91`, reached
Home with no guest reset, and made no persistent flash write.

Evidence: `.build/pending-gc-refusal-dtycwcpn/summary.json` and
`.build/pending-gc-refusal-4xt42m2y/summary.json`.

This is a **safe refusal**, not recovery. The combined stages and journal
binding encode Archive addresses. Mid-install GarbageCollect invalidates
those addresses; the current controller must stop. Post-install GarbageCollect
has separate passing emulator controls. This pending-install test used no
calculator hardware and did not guest-install the carriers or controller.

Run from a previously built complete fixture:

```text
python tools/validate_first_home_pending_gc_refusal.py --fixture .build/first-home-raw-three-tfgtdngv
python tools/validate_first_home_pending_gc_refusal.py --fixture .build/first-home-raw-three-tfgtdngv --case torn1
```
