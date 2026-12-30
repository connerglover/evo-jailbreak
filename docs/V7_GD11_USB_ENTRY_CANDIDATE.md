# Armed GD11 recovery USB entry

`tools/run_gd11_recovery_usb_entry.py` is the only proposed physical entry for
the distinct GDR11 v2 controller. Its default CLI prints a read-only status.
The reviewed entry and controller flags are enabled in commit `079d42d`.
The exact arm token and a port are still required for a physical attempt.
The default command and a wrong-token no-port check were verified without
opening COM4. The one-use physical attempt has since completed; see
[the physical result](V7_GD11_PHYSICAL_RESULT.md).

The entry pins exact SHA-256 values for the reviewed controller and fake
validator. It checks the original ambiguous GD11 evidence and refuses any
existing global one-use claim, recovery boundary, or independent evidence
marker. It creates the fixed recovery evidence directory exactly once and
flushes its parent directory before constructing `PhysicalBackend`. A rerun
or a partial existing directory fails closed. It then passes that backend to
the reviewed controller; the entry has no default writer call.

Independent review checked the exact two-flag and controller-hash diff, the
enabled no-port check, a disposable emulator run through the entry and
adapter, and the resulting GD12 parent certificate. The arm token is an
explicit gate, not a secret. The fixed claim, evidence marker, and boundary
now exist and prohibit replay.

`python tools/validate_gd11_recovery_enabled_noport.py` passed after
enablement. The earlier fake-only checks and the disposable guest entry run
also passed; see `tools/validate_gd11_recovery_entry_guest.py`. None of these
checks accessed COM4.
