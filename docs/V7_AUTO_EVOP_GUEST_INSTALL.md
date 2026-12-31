# Guarded auto-EVOP hook installation in the guest

`python tools/validate_v7_auto_evop_install_guest.py` starts from a fresh copy
of the pinned pre-upgrade emulator flash. It sends and runs every nonempty
stage from the source-built 7,168-byte GCFIXC candidate through the guest
Python app. Data slots 4 and 5 are all erased bytes and have no writer; the
29 actual stages are indices 0–3 and 6–30.

For each stage the validator checks the pinned program hash, unchanged
persistent flash after RAM transfer, the expected native result, zero resets,
and an exact byte boundary after execution. It checks the entire signed span
each time. The final active GCFIXC record and persistent flash match a
separately constructed host fixture byte for byte. Evidence is in ignored
`.build/v7-auto-evop-install-y7_7avef/summary.json`.
A separate cold boot from a copy of that guest-installed flash returned the
expected Home screenshot SHA-256
`a9e46fe62a7024878c4efe26ccd08f247e0ab0c06e2983e6d41504fce91b8e44`
with zero resets; the signed and Archive flash spans were unchanged. The
emulator's trailing flash-file metadata changed, so whole-file SHA-256 is not
the persistence check.

This closes the guest transfer gap for the **default 1,340-byte EVCOMP
carrier** hook image. The [boot handoff test](V7_AUTO_EVOP_BOOT_GUEST.md)
previously used identical hook bytes but inserted them into copied flash on
the host. The two checks are separate; an end-to-end trial that starts with
the guest-installed hook and performs Reset RAM is still needed. These stages
are tied to one emulator Archive layout and have no physical transfer path.
