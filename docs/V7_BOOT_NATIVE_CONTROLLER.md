# Boot-time native installer continuation

`tools/validate_v7_boot_native_controller.py` independently replays the v7
post-GarbageCollect handoff on disposable emulator flash. It transfers the
source-generated `EVSA` wrapper, then uses the calculator OS Reset RAM path.
It does not open Python File Manager or launch a RAM script. On the first Home
callback, marker `0x55` appeared and the exact active `GCFIXC` record was
installed while `GCFIXD` was retired. Signed images and the other active
Archive records were preserved.

The negative control changes one byte in the archived `EVSA` payload before a
fresh cold boot and Reset RAM. The callback returned marker `0x65`, did not
install `GCFIXC`, and made no persistent flash change. This distinguishes
native controller execution from merely restoring a Python program to RAM.

Evidence: `.build/v7-boot-native-controller-nk67zfpd/summary.json`. This is
an emulator-only proof of the **equivalent native installer controller**. It
does not demonstrate invoking archived Python `DYRUN` at boot. The v7 native
callback performs the installation directly, and Python auto-launch remains
unproven. No hardware path or COM4 was used.
