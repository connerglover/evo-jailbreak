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
