# Home tile capacity for EVOP programs

The source-built EVOP menu has per-carrier titles and selected/idle Archive
icon art. It still uses EvoColor's single Home tile. Separate OS Home tiles
need more than icon assets: each selected tile must reach the right carrier
without replacing a signed App or reading stale Home state.

For pinned OS 7.1.0.4421, `tools/audit_launcher_registry.py` verifies three
launcher lookup paths that compare the launcher index with 8. Indices 1–8
belong to the eight stock App identities. The resident exploit uses index 0 for its
extra tile. In the saved final dual-hook guest state, a read-only GDB probe
found launcher pointers `0x20140600` at index 0, the seven stock pointers at
indices 1–7, and the relocated SmartPad pointer `0x20150040` at index 8.
The source and grid counts were 17, with shape `0x00050001`. Assigning a
second independent index would address an existing App or exceed the audited
lookup bounds. The standard `probe_launcher_capacity.py` refuses this state
because it expects stock SmartPad's original pointer; the live values above
were read with its `read_ram` helper and `probe_home_registry_state.py`.

The current Home repair hook adds a seventeenth source and grid descriptor
when both counts are 16. Its next source descriptor would begin at
`0x200a74e0`, only 16 bytes before the source count at `0x200a74f0`. This
suggests room for at most one more contiguous 16-byte descriptor in that
region. It does not establish that Home accepts an 18-item grid, its focus
index, title, redraw and exit handling, or a second icon provider. The
current code gates exact 16-to-17 count and a five-row, one-tile shape.
The next 16-byte source and grid slots were zero in the saved guest state.

A bounded emulator experiment can test whether a second descriptor aliases
launcher index 0 while the Home selection index distinguishes the two tiles.
It needs explicit evidence for selection dispatch, two independent icon and
title pointers, Apps-list access, App exit, GarbageCollect relocation,
Reset RAM, cold boot, and unchanged signed App pointers and images. The
dispatcher must reject unknown indices and absent carriers, and must never
cache Archive pointers across compaction. Until those gates pass, the shared
EVOMENU tile remains the supported registration path for multiple EVOP
carriers. This is an emulator analysis, not a calculator hardware result.
