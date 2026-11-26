# Physical SmartPad callback report, OS 7.1.0.4421

On 2026-11-26, the calculator owner reported running the exact two-run
[`deliver/SPHOOK.py`](../deliver/SPHOOK.py) test on a TI-84 Evo with previously
confirmed OS **7.1.0.4421**. The first run printed `NATIVE 42`. The second run
printed `NATIVE 91`. In a follow-up, the owner confirmed all four intervening
steps: quitting Python, opening SmartPad from the home grid, seeing its usual
screen, and quitting it normally.

The first output means the installer reached its native return path and its
slot and RAM guards passed. In the code, the second output requires the marker
91 at `0x2009c798`; the installed SmartPad entry callback writes that marker.
Together with the reported SmartPad visit, this is behavioral evidence that
the native callback survived Python exit and ran through the SmartPad home
tile on hardware. The second run is designed to restore the original
`0x00674390` slot pointer and clear the 64-byte temporary area; this cleanup
is inferred from the code path, not independently read from hardware RAM.

These are user-reported observations. No photos, hardware instruction trace,
RAM dump, or long-duration stability test was supplied. The corresponding
[emulator trace and screens](smartpad-hook.md) independently show the precise
Thumb instructions, marker write, normal SmartPad screen, and slot cleanup in
the emulated guest. This report does not validate a larger native shell or
third-party app loading through SmartPad.
