---
title: Integer width boundary replay
sidebar_position: 56
---

# Integer width boundary replay

The CE build uses 24-bit integer and pointer assumptions in parts of Giac.
The Evo port uses 32-bit ARM values, and some pinned Giac constructors treat
`1<<23` specially. This emulator replay checks exact arithmetic at that
boundary and above through the full FlowEVO script path.

| Expression | Pinned FlowCE host | Evo guest |
| --- | ---: | ---: |
| `2^23-1` | 8,388,607 | 8,388,607 |
| `2^23` | 8,388,608 | 8,388,608 |
| `2^24` | 16,777,216 | 16,777,216 |
| `2^31` | 2,147,483,648 | 2,147,483,648 |
| `2^32` | 4,294,967,296 | 4,294,967,296 |
| `2^64` | 18,446,744,073,709,551,616 | 18,446,744,073,709,551,616 |

Each expression was packaged separately as an inert named-file module,
transferred through guest USB, selected in the original **File → Run Script**
menu, and evaluated by native Giac. The [record](../../demo/flowce/evidence/flowevo-integer-boundaries.json)
contains the exact console strings, carrier hashes, Archive read counts, and
screen hashes. The [Thumb trace](../../demo/flowce/evidence/flowevo-integer-boundaries-native-trace.log)
entered `do_run()` at `0x00e4c418`. Normal Quit released the OS allocation
and reopened usual SmartPad. All stages reported zero guest resets.

![FlowEVO exact 2^64 result](evidence/flowevo-integer-boundaries-64.png)

## Reproduce

After building the 200 KB OS-owned XIP scanner image described in the
[memory trial](xip-memory-pressure-trial.md#reproduce-the-200-kb-result),
run:

```powershell
python demo/flowce/validate_xip_math_scripts.py `
  .build/flowce/giac-guest-<run-id> --group integer
```

For the host reference, build the pinned driver using the
[Phase 0 instructions](phase-0.md#reproduce), then run:

```powershell
wsl -d Ubuntu -- bash -lc 'ASAN_OPTIONS=detect_leaks=0 /home/conner/flowce-phase0-host/bin/hostgiac-phase0 -p -k -e "2^23-1" -e "2^23" -e "2^24" -e "2^31" -e "2^32" -e "2^64"'
```

The host executable used for this comparison has SHA-256
`9f4a0035e06a1b57a33105a6fb1ee83f9af5aa7c9cd44b9ba840748ffcdbc660`;
the guest image has SHA-256
`1ba0910a38ed0a00767852628d8154346a779b55e2b3b5a1e3e9d00fb4c21886`.
These six outputs do not settle the broader 24-bit layout and serialization
audit. No physical full-image test has reached the script menu: the first
splash key still clears RAM on hardware.
