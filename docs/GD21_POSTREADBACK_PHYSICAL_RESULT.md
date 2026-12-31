# GD21 physical postwrite readback

After the [GD21 writer result](V7_GD21_PHYSICAL_RESULT.md), a separate
one-use read-only probe completed on the TI-84 Evo. It reported `GDNEXT 86`
and `GDBLOCK 44` from source-built `GDBK21`. No flash writer was invoked.

The receipt is
`.build/usb-control/v7-data-after-gd12-2026-12-30-a/GD21-postreadback/receipt.json`
with SHA-256
`9c4058aa2fe1364de1981927b9da776721cc109fb6d2271cc5f86f5eda24f97d`.
Its claim SHA-256 is
`8bdfceaa7921378b1ea052b964ea0dd1b53b094e0da076e4428b4b0a086b7777`.
The one-use lock and claim remain in place; do not replay this probe.

Independent read-only review checked the audited GD21 parent, source and
screenshot hashes, ordered USB events, and all 26 before-and-after exports.
Every export matched the saved physical baseline for the 13 visible Archive
variables. This establishes the probed GD21 block fingerprint on hardware;
it is not a dump or proof of the entire hidden Archive header chain.
