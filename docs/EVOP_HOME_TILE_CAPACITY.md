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

`tools/probe_evop_home_18_guest.py` copied the seventeenth descriptors into
those two unused slots, set both counts to 18 and shape to `0x00050002`, all
in a disposable saved guest's RAM. Home drew two fifth-row tiles. Moving
Right changed Home's selection from index 16 to 17 without a reset. Both
tiles reached the same index-0 App callback. At callback entry, the selection
word was zero for both, and the callback registers, event buffer, and App
argument bytes were identical. Home clears the only observed origin field
before dispatch; reading it inside the existing callback cannot choose a
carrier. The nine launcher pointers, active Archive payloads, and signed
images stayed unchanged in this RAM-only experiment.

A possible next experiment is a SysTick latch: capture Home's selection index
while the 18-item grid is visible, then validate and consume that value at
the index-0 callback before Home clears its state. This is unproved. It needs
explicit evidence for race-free dispatch, two independent icon and title
pointers, Apps-list access, App exit, GarbageCollect relocation,
Reset RAM, cold boot, and unchanged signed App pointers and images. The
dispatcher must reject unknown indices and absent carriers, and must never
cache Archive pointers across compaction. Until those gates pass, the shared
EVOMENU tile remains the supported registration path for multiple EVOP
carriers. This is an emulator analysis, not a calculator hardware result.
