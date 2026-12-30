# EVOP carrier transfer snapshot

`evo_sdk.py send --transfer` and `update --transfer` now validate the outgoing
`.8py2` checksum, Archive flag, variable name, Python body, EVOP container, and
the SHA-256 recorded during packaging. They copy those bytes into the USB
journal and send that snapshot. The post-send export is compared with the
snapshot, so a changed project build file cannot silently change the transfer
or the expected result.

Before sending, `send` requires no directory entry under the chosen name.
After sending, it requires exactly one archived type-15 entry. Ambiguous RAM,
Archive, or duplicate entries stop the operation. An uncertain result is not
retried automatically. `update` still exports and validates the old carrier
before replacing it, and stores both the old export and outgoing snapshot in
its journal.

Run `python tools/validate_evop_outgoing_snapshot.py` for the fake USB control.
It changes the project file during send and update, verifies that the pinned
snapshot was sent, and checks pre-send and post-send directory ambiguity. This
is an offline control; transfer and recovery on calculator hardware remain
unverified.
