# v5 GarbageCollect and icon stress check

`tools/validate_v5_gc_hover_churn.py` exercises the guest-installed v5
`GCFIXC` image on a disposable emulator flash copy. It does not connect to a
calculator. It requires the owner's OS 7.1.0.4421 bundle and the existing
`ti84evo-emu` release binaries.

```powershell
python tools/validate_v5_gc_hover_churn.py .build/guest-resident-bundle-pbv_yvvb/working.flash
```

The tested input had SHA-256
`8f1d1b57fda257f94d99776652248e54923816e4599eac7790365e83cdd49354`.
In each cycle the tool guest-transfers an unrelated archived Python variable,
guest-deletes it by changing only its status byte, and runs the OS Catalog
`GarbageCollect` command. It checks the Done screen, compares all active
Archive records and signed images, then uses the **same live post-GC RAM
session** to open the Apps list and move focus onto, off, and back onto
EvoColor. It also opens EvoColor.

The trial under ignored `.build/v5-gc-hover-churn-oqwiiady/` passed both
cycles with zero guest resets. The physical Archive record count fell from 22
to 19, then from 20 to 19 after the second deletion. All 19 active records
were preserved. The Apps list opened after both compactions; EvoColor opened;
the selected cyan and idle muted-blue icons differed in exactly 1,080 pixels
and reselection restored those pixels. Signed-image bytes remained unchanged.
The final flash SHA-256 was
`a67f3bff76eca7baaf815b61495a275163828d728ee53f49bdddc5ab2d63200b`.

This covers two fresh deletion/compaction cycles and their live Home behavior
in the emulator. It does not establish indefinite GC endurance, hardware
reliability, or that a new installer is safe to run on the calculator.
