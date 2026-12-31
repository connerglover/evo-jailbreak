# GD14 entry candidate

`tools/run_gd14_physical_entry.py` was armed after independent conditional
review. No physical GD14 command has been run. It is pinned to the audited physical GD13
boundary SHA-256
`59173ac4f2808a02d4030e7a6234ecb5f3f058e142fb97dd263ed30890febb5a`.
It checks the reviewed offline controller, GD14 guest validator,
source-generated GDBK14 probe, and packaged GD14 writer before any stage
protocol. Its fixed entry lock and GD14 output are separate from GD13.

Both `ENTRY_PHYSICAL_ENABLED` and `PHYSICAL_WRITER_ENABLED` are now `True`.
The entry also pins the updated guest validator's normalized source SHA-256.
The default command reports read-only status without opening a port:

```powershell
python tools/run_gd14_physical_entry.py
```

The one-use protocol requires the pinned device identity, an empty RAM Python
directory, 13 visible Archive exports, fresh `GDNEXT78` and `GDBK14 42`
screens, and a second export comparison. It flushes an entry lock, evidence
marker, and claim before one GD14 writer call. Only `NATIVE 42`, RAM cleanup,
`GDNEXT79`, matching exports, and ordered screenshot/USB evidence can create
the GD14 boundary certificate. The certificate retains the generic
`v7_data_after_GD12_boundary_v1` kind expected by the stage-indexed offline
parent validator for later stages.

`python tools/validate_gd14_physical_entry_guest.py` exercises the same
protocol against disposable guest flash. Its physical serial functions are
replaced with functions that fail if called. The guest bridge models device
info, 13 exports, and named RAM cleanup; it does not establish calculator
serial timing. No GD14 calculator writer has run.

If a future physical writer result is ambiguous, retain the one-use lock and
claim. Inspect transport events, then make only read-only `GDNEXT`, `GDBK14`,
and Archive export checks against the saved 13-file baseline. A missing
result screenshot remains ambiguous. An erased, complete, or partial target
requires independent reconciliation; none retires the claim by itself. Do not
retry GD14 automatically.
