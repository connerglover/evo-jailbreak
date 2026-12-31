# Portable v7 installer preflight

The explicit-input v7 ZIP can be checked against the guarded desktop
controller without a calculator. Run this after building the ZIP described in
[the portable release guide](V7_PORTABLE_RELEASE.md):

```powershell
python tools/validate_v7_portable_installer_bridge.py --zip .build/my-v7-build/evo-sdk-release-v7-portable.zip
```

The control checks the pinned whole-ZIP SHA-256, all 63 payload hashes, and
the ZIP index before extracting to a new evidence directory. It loads the
extracted 41-stage and five-wrapper manifests, then calls the actual v7
desktop controller's **read-only** `gate(fresh=True)` with a fake USB backend.
That backend supplies the saved 13-variable Archive exports. The control
requires `GDNEXT 64`, the expected GCRES layout, and a matching export backup.
The controller journal binds to the verified portable ZIP hash; a resume
against the older fixed-package hash is refused. A changed device identity,
Archive layout, or export is also refused. The summary and fake controller journals are written under an
ignored `.build/v7-bridge-*` directory.

This does not enable a portable physical install. The physical controller's
stage paths and USB adapter still point at fixed local `.build` directories,
and its general installer remains disabled. A later hardware entry point must
accept the verified extracted package path throughout stage execution, retain
the device-bound journal and backup checks, and pass supervised device tests.
This control opens no serial port and performs no flash write or Reset RAM.
