# Deferred Reset RAM status trace (emulator)

`tools/probe_v7_e_reset_status_variants_guest.py` exercises the one-use `EVRST`
checkpoint on disposable OS 7.1.0.4421 guest flash. It transfers and runs the
guarded Python program through guest USB. Only the argument to the OS deferred
status writer at `0x00118725` differs between the two cases. It does not open
COM4 or touch calculator hardware.

| Status argument | First bounded route after writer | Meaning |
| --- | --- | --- |
| 11 | secure reset at `0x100b2642` | Did not reach the OS RAM clearer first. |
| 12 | OS RAM clearer at `0x0038089c` | Canonical Reset RAM route. |

Both trials consumed the `EVRST` one-use bit and otherwise preserved the
Archive and signed-image region of the pinned GCFIXC guest flash, including the
13 archived user records. Guest transfer also writes the temporary Python
program in the calculator's variable-storage region.
The guest fixture's later SecureFault can reboot the system and display the
same **RAM Cleared** screen. A screenshot or `resets: 1` alone cannot establish
which deferred status performed normal OS RAM clearing.

Read-only OS disassembly explains this distinction. The deferred writer at
`0x00118724` marks the current task status. The consumer at `0x00380638`
compares that status with exactly `12`: the status-12 branch sends message `114`
with argument `4` through `0x00380924`; other statuses pass through a 27-entry
lookup at `0x00380930`. A later comparison at `0x00380734` calls the RAM
clearer at `0x0038089c` only for status `12`. This bounded path exposes no
no-prompt flag or alternative status that clears RAM. It does not prove no
such facility exists elsewhere in the OS.

The next useful investigation is the message-114 consumer or a supported
post-clear boot callback. The one-click installer still needs to leave the
**RAM Cleared / PRESS ANY KEY** prompt and resume its archived controller
without a physical key press. Do not use status `11` as a reset substitute.
