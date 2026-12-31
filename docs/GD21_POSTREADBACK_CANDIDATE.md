# GD21 postwrite readback candidate

The calculator's audited GD21 boundary is SHA-256
`d6b3f683c51749fb77971de57488db3e901be785ef447c82a998fcf463fc5e85`
with `GDNEXT 86`. The earlier GD20 readback candidate requires `GDNEXT 85`
and is now stale for that physical stage. Its files and one-use semantics were
left as they were.

`tools/run_gd21_postreadback_candidate.py` is a separate **disabled**
physical candidate. Its fixed physical output and sibling lock are distinct
from GD21's writer entry and from the GD20 readback candidate. Its CLI only
reports status and rejects a port argument. The disposable guest entry pins
the independently reviewed GD21 certificate, source-builds GDBK21, and
checks identity, empty Python RAM, and 13 physical-content export hashes.
It writes a durable one-use lock and claim before any temporary probe runs.
Fresh screenshots must show `GDNEXT 86`, then `GDBLOCK 44`; OCR, program
hashes, timestamps, ordered USB events, RAM cleanup, and exports are checked
before a separate receipt is saved. Any uncertain probe result retains its
lock and claim and cannot be replayed automatically.

The guest test uses the saved post-GD21 emulator image and models identity
and exports from physical evidence. It does not read the connected device.
If the physical status has advanced beyond `GDNEXT 86`, this receipt must
refuse. A 256-byte block readback does not establish the complete raw Archive
header chain, later D/E stages, or GarbageCollect durability.

`python tools/validate_gd21_postreadback_candidate_guest.py` checks guest
success, persistent flash preservation, and refusal after replay, timeout,
wrong status, wrong block, and export drift. It also checks that `--port COM4`
is rejected and that fixed physical paths stay untouched. No COM4 was used.
Evidence: `.build/gd21-postreadback-guest-we9fvk8o/summary.json`.
