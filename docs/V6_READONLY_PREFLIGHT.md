# v6 visible Archive preflight

`tools/preflight_resident_v6_usb.py` is an explicit read-only USB check for the
local TI-84 Evo OS 7.1.0.4421 candidate. With no arguments, it verifies the
saved 13-variable baseline and opens no serial port:

```powershell
python tools/preflight_resident_v6_usb.py
```

When the calculator and its backup are available, `--read-device` requires a
port. It issues only `--get-info`, `--list-files`, and `--get-file` through the
pinned Evo USB client. It checks product 23 and OS 7.1.0.4421, requires the
13 visible Archive entries to match the pinned names, types, and data sizes,
exports each one to a new directory, and compares wrapper bytes and Evo
checksums with the saved pre-GC baseline. It checks device identity and the
directory again after exporting. It sends no Python program or key press.

```powershell
python tools/preflight_resident_v6_usb.py --read-device --port COM4 --output .build/usb-control/v6-visible-preflight
```

The client's directory request includes `gotohome=1`, so it may move the
display to the Calculator screen. The exported files and `summary.json` stay
in the new output directory. The summary hashes stable device attributes
without printing the device ID.

`python tools/validate_resident_v6_readonly_usb.py` passed using real guest
USB info and directory responses from a disposable emulator flash copy, plus
a fake transport for the 13 exports. The guest reads left the flash file
byte-identical. Controls rejected a tampered export, duplicate, missing, and
changing directory entries, wrong OS and product values, a duplicate device
identity field, and a tampered local baseline. Evidence is under ignored
`.build/v6-readonly-usb-validation-_wn3i_6f/`.

This check covers **visible** Archive variables. The hidden GCFIXB record and
erased target span require a separate read-only native layout probe and a
recovery plan before any v6 writer can be enabled. This preflight does not
enable or run v6 hardware probe, transfer, or install modes.
