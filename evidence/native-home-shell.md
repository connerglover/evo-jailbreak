# Native SmartPad app shell emulator run

On 2026-11-26, `python tools/validate_home_shell.py` passed against the supplied
OS 7.1.0.4421 bundle and sibling `ti84evo-emu` checkout. The matching
transfer file is [`deliver/HOMESH.py`](../deliver/HOMESH.py), SHA-256
`00ab092c6b17f60c14a25cbb9790330803eb09d92e5f1a6d85da119bdae47bfa`.
The linked native stage is 1,100 bytes, SHA-256
`a8157446a8d34dc3e80ad63acab12ed18cbf2a7b8f9e478c615252ab02b906cd`.
The installer Thumb payload is 1,332 bytes, SHA-256
`32a9025b9edc1579ba5944edcbff57ae72b839a63647ba8ad6492594bb6b9b0d`.

The validator used the guest USB variable transfer and guest keypad. It did
not patch guest RAM with GDB. On the first Python run, `NATIVE 42` installed
the guarded SmartPad record. After Python exit, the guest entered SmartPad and
the trace reached `0x200ab000: push {r4, lr}`, the first native C menu
instruction. The native menu appeared in the [captured screen](native-home-shell-asm.png).

Enter selected each app from the `apps.json` manifest. The guest trace reached:

| Source | Guest instruction | Displayed result |
| --- | --- | ---: |
| `payload/answer.c` | `0x200ab300: movs r0, #85` | 42 |
| `payload/ninety_nine.S` | `0x200ab304: movs r0, #199` | 99 |
| `payload/sum.c` | `0x200ab308: movs r3, #0` | 42 |

The validator read the selected index and result from guest RAM after each
key sequence. It also checked the `0xa5a5a5a5` arena tail after Python exit
and SmartPad use. The second Python run returned `NATIVE 95`, restored the
SmartPad launcher slot to `0x00674390`, cleared the marker, and cleared the
4 KiB arena. Every guest step reported `resets: 0`. The complete raw output,
screenshots and states for this run are under `.build/home-shell-4txmv611/`;
running the validator creates a fresh such directory.

This proves the guest executed a compiled native C menu and linked C/ASM app
sources through a guest-facing delivery path in the emulator. It does not
prove that the unreserved `0x200ab000` region is safe on a physical calculator.
Only the smaller launcher callback and drawing probes have been reported
working on the owner's hardware so far.
