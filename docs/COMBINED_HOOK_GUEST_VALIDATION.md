# Combined GCFIXC guest installation

The combined hook builder accepts a measured Archive layout and a replacement
header whose name metadata matches the active GCFIXC record exactly. The pinned
OS 7.1.0.4421 source uses 16 bytes of UTF-16 name slots for the six-letter
name. Synthetic records may use 12 bytes. A replacement with different name
metadata is rejected before any stage is built.

Run from the repository root:

```powershell
python tools/validate_combined_hook_install_guest.py
python tools/validate_combined_hook_postflight_guest.py <output directory printed above>
python tools/validate_combined_hook_reset_gc_guest.py <output directory printed above>
python tools/validate_combined_payload_guard_guest.py
```

The first command builds guarded stages from pinned local data and a copied
`fresh-marker.flash`, transfers each stage into the disposable emulator guest,
runs it through Python, and checks every persistent flash byte against the
expected single-stage write. It checks the executable SHA-256 immediately
before each transfer. The current real hook has 40 non-erased 256-byte chunks,
so it produces **43 stages**: 40 data, header tail, retire old, and header
magic. The 58-stage synthetic test fills all 55 data chunks.

The postflight starts from that guest-installed flash. It tests a 16-byte
interrupted first-block prefix on a fresh separate copy on every invocation
and confirms whole-word
resume stays inside the first stage. It then checks cold Home, distinct and
stable selected/idle EvoColor icons, GarbageCollect's active Archive and
signed-image integrity, post-GC cold Home and icon, and the Apps list. Both
Home checks inspect the emulator RAM grid and hook state; an animated stock
tile makes a whole-screen pixel hash unstable.

The builder now requires a full data fingerprint for every other Archive
record. The focused guest control compiled the new guard and ran its first
stage twice. Clean Archive returned `NATIVE 42` and wrote exactly the intended
stage bytes. A one-byte change inside an existing user payload returned
`NATIVE 46` with no persistent flash write. This control covers the new guard
on one stage; the earlier full 43-stage run predates that guard.

The Reset RAM continuation check copies the completed guest-installed flash,
transfers a matching EVCKPB checkpoint and EVCOMP carrier in the emulator,
then arms EVRST and invokes the OS Reset RAM menu. On the pinned run, the
first 256 GD00 bytes appeared at `0x00fa8914`, the marker was consumed, and
all 244 changed persistent bytes were confined to that block and marker.
The post-resume GarbageCollect retained all active Archive records and signed
bytes. Both cold Home states passed the 18-tile RAM assertion. Selected and
idle icons remained distinct and unchanged, and the Apps list opened. Its
confirmed output was `.build/combined-hook-reset-gc-0y0ed40c`.

On the pinned disposable run, all 43 guest stages passed. Manifest SHA-256:
`8fc69bfff9e9efbd657b8b2e64dc1336f97e07501934311b59a35019fc3cc56d`.
GarbageCollect menu and completion screens matched the expected controls;
the post-GC Apps list SHA-256 was
`6f9f058be2eb27047b6f5a6ec8434b7add6e65860877c7c1f204ad7bd7b1bcc9`.

These checks use the emulator and copied local flash only. They do not validate
a calculator-side installation or the one-click flow on physical hardware.
The guest-installed 43-stage input package predates the newer per-record payload
guards, so this run does not validate those guards in the full Reset RAM flow.
