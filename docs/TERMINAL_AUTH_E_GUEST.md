# Authenticated fallback guest installation

`tools/validate_terminal_authenticated_e_guest_install.py` builds the
read-only 32 KiB `GCFIXE` candidate from the pinned OS 7.1.0.4421 source and
installs it on a fresh disposable emulator flash. The script does not access
USB hardware or modify the sibling emulator source.

The saved run is `.build/terminal-auth-e-guest-km8uz382/summary.json`.
Twenty-seven non-erased 1 KiB data blocks, one header-tail stage, and one
header-magic stage ran as guarded guest Python/native programs. Every stage
had zero guest resets, the expected success screen, and an exact target-only
persistent flash change. The final Archive matches an independently built
host candidate byte for byte; the signed-image region is unchanged.

With the old `GCFIXC` still active, cold boot selected the EvoProbe tile and
OS Reset RAM returned to the same Home state with one expected reset and no
persistent change. A separate damaged-old-C input was sent only the first E
stage: it displayed `NATIVE 46`, had zero guest resets, and made no persistent
write. The refusal screenshot is `negative.png` in the saved run.

This checkpoint installs **E only**. The candidate is the read-only verifier
from [the host-seeded authentication trial](TERMINAL_AUTHENTICATED_FIRST_HOME.md),
bound to the older replacement-C bytes. It does not install `EVJOUR`, retire
old C, stage new C, or write activation magic. The corrected no-retire-old-E C
package has different bytes and needs a fresh binding and full guest trial.
No physical calculator has run this candidate.
