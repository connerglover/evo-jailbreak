# Boot-time stage gap

The v7 resident callback automatically installs `GCFIXC` after the grouped
`EVSA`–`EVSD` modules and `EVCKPA` checkpoint are archived. That is a native
equivalent of the **last** part of `DYRUN`. It does not execute the archived
Python `DYRUN` script or the earlier `GD00`–`GDxx` data writers.

The order matters: `tools/build_resident_v7.py` builds `GCFIXD` from a fixture
that already has the 12,288-byte resident record installed. Its 41 guarded
writer stages *create* that record. The first-Home callback cannot recover
one of those writers until an earlier persistent callback is installed.

## One-stage layout control

The source-generated v7 `GD00` writer is bound to erased target
`0x00fbd8e8` and the active 4 KiB `GCFIXB` source record. A guest-installed
12 KiB resident hook occupies that exact target span and retires the 4 KiB
hook. On disposable emulator flash, transferring and manually running the
same pinned `GD00` program produced:

| Flash layout | Result | Persistent bytes changed |
| --- | --- | ---: |
| Original 4 KiB `GCFIXB`, erased target | `NATIVE 42` | 243, all within the 256-byte GD00 block |
| Installed 12 KiB resident hook at target | `NATIVE 46` | 0 |

Both runs had zero guest resets and preserved the signed images and all other
active Archive records. The positive block matched the v7 manifest SHA-256
`9f92bc367c5637f4f65ac2051eff1ee77750d241dc0a3c555ab70d0d7a88cdec`.
Reproduce with `python tools/validate_v7_early_hook_gd00_collision.py`;
evidence is under ignored `.build/v7-early-hook-gd00-collision-*/`.

This is a **manual Python invocation** control, not boot continuation. It
shows that simply installing the available 12 KiB resident hook first cannot
run the existing v7 GD00 manifest. An earlier hook requires a new source
layout and regenerated writer guards, or a way to upgrade the 4 KiB hook
without occupying this target.

## In-place 4 KiB hook capacity

An offline source build extracted the 640-byte native GD00 payload from the
pinned stage program and compiled the existing Archive stage decoder for a
hypothetical minimal 1,500-byte GD00 Archive wrapper. This is a capacity
candidate, not a valid transfer package. That decoder is 660 bytes **before**
a Home wrapper or boot-copy changes. The current active 4 KiB `GCFIXB` data has 361 erased
bytes in total; its largest contiguous erased run is 104 bytes. A byte-level
scan found zero halfword-aligned positions where programming the decoder over
the existing bytes would obey flash's 1-to-0 bit rule. The pinned GD00 target
remained erased. Reproduce with
`python tools/validate_inplace_gd00_capacity.py`; evidence is under ignored
`.build/inplace-gd00-capacity-*/`.

This rules out an **in-place copy of the current source-built decoder** while
preserving this exact hook and target. It does not prove that no smaller,
different design could fit. The GD00 stage source itself is presently a RAM
Python program; an Archive module transfer before its write would also consume
space and require a new source-bound target address. A working early resume
path therefore needs a layout and manifest redesign, or a substantially
smaller hook that can access durable stage code elsewhere without occupying
GD00's target.

## Bounded Reset RAM experiment

I tried to reuse the host-relocated `DYSTG12` first-Home fixture in
`.build/resident-first-stage-okav7nkl/` as a fresh Reset RAM continuation
control. The positive flash SHA-256 is
`9bc2c15736e6208d90d63bf7eedf1f0883dd074cd5dc65134fa6c3e242e29b5c`;
the damaged flash SHA-256 is
`d4b5b00d672c8f82771b38a259077be475d5a3a5c3809f93247a0d80081d5c37`.
They differ at 254 target bytes and one archived stage byte. The positive
image already contains the written 256-byte block. The damaged image has an
erased target and a one-byte damaged archived stage. Repairing just that byte
would create an erased-target positive case.

The emulator refused loading the saved Home RAM state with the repaired flash:

```text
save state does not fit this machine: save state was taken with other flash contents (flash file or security registers changed since)
```

The refusal occurred before any guest step or Archive write. The state is
bound to its flash image, so a host-side flash edit cannot simulate a guest
transfer between Home and Reset RAM. This failed setup is not evidence about
whether the callback would run after Reset RAM. The existing cold-boot
`DYSTG12` proof remains valid, but it is host-relocated and cannot be sent to
the calculator as a package.

## Next emulator experiment

Build an **earlier transferable resident record** and regenerate its target
manifest so the hook and one `GDxx` target do not overlap. Its first-Home
callback must select exactly that archived stage. Start from a guest-installed
hook and transfer the stage through the guest USB client, producing a matching
flash and RAM state. Then request OS Reset RAM without editing flash on the
host. Compare the target block, every other active Archive record, and signed
images before and after. Repeat with one damaged archived stage; it must
refuse without any persistent flash change. Only this sequence would establish
stage continuation for a revised v7 package path.

This is emulator analysis only. It neither changes the physical installation
procedure nor authorizes replay of an ambiguous physical writer.
