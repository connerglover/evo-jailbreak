# Disabled GD11 recovery USB entry

`tools/run_gd11_recovery_usb_entry.py` is the only proposed physical entry for
the distinct GDR11 v2 controller. Its default CLI prints a read-only status.
The armed path is disabled by `ENTRY_PHYSICAL_ENABLED = False`, and the
controller's `PHYSICAL_WRITER_ENABLED` is also false. Supplying a port and arm
token now fails before constructing a backend or opening COM4.

The entry pins exact SHA-256 values for the reviewed controller and fake
validator. It checks the original ambiguous GD11 evidence and refuses any
existing global one-use claim, recovery boundary, or independent evidence
marker. It creates the fixed recovery evidence directory exactly once and
flushes its parent directory before constructing `PhysicalBackend`. A rerun
or a partial existing directory fails closed. It then passes that backend to
the reviewed controller; the entry has no default writer call.

Independent review would have to explicitly change both physical enable
flags, update the pinned file hashes after any code change, and invoke the
CLI with `--port` and its exact `--arm-token` value. Those actions have not
occurred. The arm token is an explicit gate, not a secret or substitute for
review. The physical writer remains disabled.

`python tools/validate_gd11_recovery_usb_entry.py` passed fake-only checks:
default CLI read-only, disabled armed CLI refusal before a backend, one-time
evidence directory creation, rerun and partial-directory refusal, and wrong
token refusal. It uses a fake port string and never accesses COM4.
