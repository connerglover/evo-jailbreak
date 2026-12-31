# Custom icon across the dual-hook lifecycle

`python tools/validate_v7_dual_icon_lifecycle.py` starts from the saved
disposable guest flash after the GD17 → `GCFIXD` → `GCFIXE` → `GCFIXC`
sequence. It verifies that input's SHA-256
`25e6c9816166c7e81458c37b33e54856e11ee82e048dcd2b09426b8ab463a616`,
the active and retired hook states, the 13 original user records, and signed
images. It copies the flash and **does not replay the 67 install stages**.

On cold boot, EvoColor's selected cyan icon and idle muted-blue icon differed
in 1,080 pixels. Reselecting restored the selected pixels. Three additional
idle samples were byte-identical. The script then used the OS GarbageCollect
command on the disposable copy, checked Home and the Apps list before and
after it, and repeated the icon samples after a fresh boot. It performed OS
Reset RAM, opened the Apps list, booted fresh again, and repeated the icon
samples a third time.

The selected icon crop SHA-256 was
`8279d54f82a3612590eeb9dde7080056e5253543915a2f0fbf3ee7e79a461f8e`
at all three boundaries. The idle crop SHA-256 was
`33ffa29ce99a4e83a0625b5584851ac11be7bb7b0974059b4620f3920c004102`
at all three. Active Archive content, the original user records, and signed
images were preserved across GarbageCollect and Reset RAM. Evidence:
`.build/v7-dual-icon-lifecycle-5gihufbv/summary.json` and its screenshots.

This proves focus rendering and tested lifecycle behavior only on the saved
guest image. It does not measure flicker on a physical display, validate the
67-stage hardware install, or authorize a calculator-side flash write.
