# Archive size and USB sender controls

These are disposable OS 7.1 emulator trials. They do not establish calculator
hardware behavior or validate the complete installer. The probes start from the
pinned `e40fd609...` flash fixture, add records only to copies, save the cold
screen and reports, and verify Archive bytes remain unchanged through the send.
Run them with the emulator's release `evo-cli.exe` and `evo-jailbreak.exe` built
next to this repository.

| Fixture | Records | Cold screen | Guest resets | USB RAM Python send |
| --- | ---: | --- | ---: | --- |
| Tiny Python additions | 23, 60, 68 | Home | 0 | Exit 0; no `Remote("BZ")` |
| Tiny Python additions | 65, 66, 67 | RAM Cleared | 1 | Exit 0; no `Remote("BZ")` |
| Fixed 67, 64 through 16,384 source bytes per added record | 67 | RAM Cleared | 1 | Exit 0; no `Remote("BZ")` |
| Fixed 67, 41 carrier-shaped records plus 3 fillers | 67 | RAM Cleared | 1 | Exit 0; no `Remote("BZ")` |
| Fixed 67, callable 32 KiB GCFIXE plus 41 carrier-shaped records | 67 | RAM Cleared, then Home after Enter | 1 | Exit 0; no `Remote("BZ")` |
| Fixed 67, unique carrier names | 67 | RAM Cleared | 1 | Exit 0; no `Remote("BZ")` |
| Same fixture, second active carrier also named COMBA | 67 | TI boot logo | 2 | Exit 1; `Remote("BZ")` |

In the last case, Enter dismissed the RAM Cleared screen **before the USB
send**. The wrapper then recorded callback return **85** and showed the known
Home screenshot. That is stronger evidence of an operational boot
path than a successful USB send alone. The cold screen in the one-reset cases
is the calculator's **RAM Cleared / PRESS ANY KEY** screen, not Home. The count
pattern is nonmonotonic, so these trials do not define a count or size limit.
They also do not explain the earlier `Remote("BZ")` in a fixture later found to
have a broken first-Home callback. The root cause of that `BZ` remains
unproven. A duplicate **active** Python name reproduces `BZ` in an isolated
malformed-boot control, but the earlier failing fixture had unique active
carrier names. This does not establish a transport-level name rule. No physical
USB device was involved.

Reproduce with:

```powershell
python tools/probe_usb_archive_count_guest.py
python tools/probe_usb_archive_payload_size_guest.py
python tools/probe_usb_archive_carrier_shape_guest.py
python tools/probe_usb_archive_live_hook_guest.py
python tools/probe_usb_archive_duplicate_guest.py --unique-control
python tools/probe_usb_archive_duplicate_guest.py
```

Each command prints its `.build/usb-archive-*/` evidence directory containing
`summary.json`, cold screenshot and emulator report, and USB sender report. The
active-E probe also saves `dismiss.png` and the callback marker.
