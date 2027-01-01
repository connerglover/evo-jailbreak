# Archived module import control

This is an OS 7.1.0.4421 emulator experiment, not a calculator installer.

`python tools/probe_archive_import_open_guest.py` puts two small Python module
records into a **host copy** of Archive. A tiny RAM controller imports them in
order. The pinned rerun in `.build/archive-import-open-snsxs8e9/summary.json`
showed `IMPORTA` and `IMPORTB`, zero resets, and no persistent flash change.

A second host copy changes only the first module body, preserving its name and
size. The same controller then printed `ALTERED` and `IMPORTB`. This proves
that sequential Archive imports work in the emulator and that the controller
currently executes changed module source without authenticating it. The
tested Python environment also raised `AttributeError` for `open('COMBA.py')`;
`uctypes` was unavailable in a separate read-only trial. Pure Python source
inspection has no verified path here.

The combined GCFIXC stage builder fingerprints every Archive payload. If an
installer module is added before building a stage, that stage's code would
need to contain a hash of its own module body. Appending modules after stage
generation moves the protected free boundary into those records. A future
on-calculator controller needs a narrow module-body exclusion from the stage
guard **and** a separate guest-side exact module preflight before import.
All user Archive payloads and every Archive header must remain guarded. No
such exclusion or native preflight is enabled by this experiment.

No calculator hardware, signed image, or emulator source was changed.

## Full-size native module blocker

`python tools/probe_fullsize_archived_native_import_guest.py` host-seeds two
previously successful, 12.6/12.8 KB combined native stage programs as Archive
modules and imports them with a tiny RAM script. The pinned emulator rerun in
`.build/fullsize-archived-import-goojm1w2/summary.json` printed `LAYOUT
MISMATCH` twice. It requested zero resets and changed no persistent or signed
flash bytes. The imported loader's own MicroPython object-layout check refused
before native code ran.

A separate two-pass experimental layout used fixed-size modules, narrowly
excluded only those module bodies from stage FNV guards, and passed the compact
SHA-256 plus header-chain preflight. Its imports still printed `LAYOUT
MISMATCH`. Import-only execution on that same fixture did too, so the SHA
preflight did not cause the mismatch. That discarded experiment's disposable
evidence is `.build/archived-combined-sequence-xax6esfe/`; the opt-in guard
changes were reverted. The ordinary stage builder still guards every Archive
payload. This Archive-import route has no working native stage execution and
must not be used as an installer.
