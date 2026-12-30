# Boot-time stage gap

The v7 resident callback automatically installs `GCFIXC` after the grouped
`EVSA`–`EVSD` modules and `EVCKPA` checkpoint are archived. That is a native
equivalent of the **last** part of `DYRUN`. It does not execute the archived
Python `DYRUN` script or the earlier `GD00`–`GDxx` data writers.

The order matters: `tools/build_resident_v7.py` builds `GCFIXD` from a fixture
that already has the 12,288-byte resident record installed. Its 41 guarded
writer stages *create* that record. The first-Home callback cannot recover
one of those writers until an earlier persistent callback is installed.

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

Build an **earlier transferable resident record** whose first-Home callback
selects exactly one manifest-bound `GDxx` writer. Start from a guest-installed
record and transfer that stage through the guest USB client, producing a
matching flash and RAM state. Then request OS Reset RAM without editing flash
on the host. Compare the target block, every other active Archive record, and
signed images before and after. Repeat with one damaged archived stage; it
must refuse without any persistent flash change. Only this sequence would
establish stage continuation for the v7 package path.

This is emulator analysis only. It neither changes the physical installation
procedure nor authorizes replay of an ambiguous physical writer.
