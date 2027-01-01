# First-Home raw four-stage control

`python tools/validate_first_home_raw_four_guest.py` extends the
[three-stage control](FIRST_HOME_RAW_THREE_CONTROL.md) by adding `COMBD` and
guarded combined stage 3. It uses a disposable, host-seeded OS 7.1.0.4421
flash fixture. The controller checks the complete Archive carrier hashes,
the ordered journal prefix, and stage results on the first Home callback.

This is an emulator control. The carrier consistency manifest remains
unsigned, and the stage and journal addresses are pinned to the pre-GC
Archive layout. Do not transfer these generated files to a calculator.

The validator tested fresh and resumed journal progress 0–4, torn slot
recovery, isolated carrier/manifest/journal corruption, and OS Reset RAM after
all four stages. The `COMBD` corruption control refused with marker 91 before
any persistent write. The completed run is recorded at
`.build/first-home-raw-three-5y1lr4ey/summary.json`; future runs write
`.build/first-home-raw-four-*/summary.json`. Valid cases had zero unexpected
guest resets, exact persistent flash changes, and unchanged signed images.
The terminal App activation stage was not executed.
