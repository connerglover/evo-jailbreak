# Manifest migration for an early resident installer

The current v7 package installs a 12,288-byte `GCFIXD` record with 41 guarded
Python stages, then transfers five follow-up Archive records. Its first-Home
callback can complete the final `GCFIXC` handoff after Reset RAM. It cannot
resume one of the stages that create `GCFIXD`, because the callback is absent
until those stages finish. An autonomous installer needs a resident controller
**before** the first interruptible data writer.

`python tools/validate_v7_manifest_migration.py` reads the pinned 14-record
emulator source, its source-built v7 manifest, and the wrapper manifest. It
does not create a flash image or open USB. On that source, active `GCFIXB` has
data at `0x00fc0914` and its header at `0x00fc1914`. The existing `GCFIXD`
target is the adjacent erased span:

| Record | Data start | Header start | Bytes including header |
| --- | ---: | ---: | ---: |
| Current v7 `GCFIXD` target | `0x00fbd8e8` | `0x00fc08e8` | 12,332 |
| Hypothetical 12 KiB early record | `0x00fbd8e8` | `0x00fc08e8` | 12,332 |
| Rebasing a second 12 KiB record immediately below it | `0x00fba8bc` | `0x00fbd8bc` | 12,332 |

Both 12,332-byte spans are erased in the **pinned disposable source**. The
second record's address is 12,332 bytes (`0x302c`) below today's target. The
existing package has 38 non-erased 256-byte data writers and three header or
retirement stages. Its 41 local Python stage files total 153,910 bytes; the
five follow-up wrapper files total 60,934 bytes. These file sizes are not
Archive allocation sizes.

## Required sequence and binding

1. Read-only preflight must identify OS `7.1.0.4421`, one active `GCFIXB`,
   the three App headers, the complete Archive chain, a free target, and all
   saved user records. Export and hash the 13 visible archived variables;
   fingerprint the hidden hook separately. Refuse a changed or occupied span.
2. Build a transferable early record that preserves the current Home, App,
   GarbageCollect, and icon behavior while selecting **one** manifest-bound
   data stage at first Home. Install and activate it with guarded, recoverable
   writes; retire the old hook only after the new header and code verify.
3. Make stage code durable before requesting Reset RAM. If stage carriers are
   archived below the early hook, measure their **actual Archive record spans**
   and place the final target below them. With `W` bytes of intervening active
   records, the table's final data/header addresses both decrease by `W`.
   Thus `0x00fba8bc` is valid only when `W = 0`; the present v7 manifest cannot
   be reused after even one intervening Archive transfer.
4. Regenerate the final resident image for the measured layout. Rebuild every
   data-stage address and payload hash, the header-tail and magic stages, old
   record retirement, OS/App header fingerprints, source-hook span guard,
   next-stage probes, follow-up `EVCKPA`/`EVS*` modules, package index, and
   release ZIP. Source-bound checks must reject a stale package even when
   the record lengths happen to match.
5. After each writer, derive progress from complete target bytes and a durable
   checkpoint. A full matching block is a no-op; an erased block may be
   written; a partial or mismatching block refuses until its exact state is
   diagnosed. Reset RAM before and after each boundary must either resume the
   one intended stage or stop with the source Apps usable. The test must use
   guest Archive transfers, since emulator save states reject host edits to
   flash made after the state was saved.

The earliest bootstrap remains a separate problem. The current 4 KiB
`GCFIXB` does not contain the stage dispatcher, and the tested 660-byte
decoder cannot be placed in its available flash bits (see
[the capacity check](V7_BOOT_STAGE_GAP.md)). A second 12 KiB hook can host it,
but installing that hook still requires a guarded bootstrap before automatic
resume exists. A complete one-click flow must either provide a smaller
compatible bootstrap in `GCFIXB` or prove a transferable, interruption-safe
bootstrap sequence. The address calculation above does **not** solve that
bootstrap.

## Current calculator boundary

The physical calculator is no longer at the pinned erased source. Hardware
reported completed `GD00`–`GD10` blocks, and the original `GD11` attempt has
an ambiguous USB outcome with a one-use journal. A later independent target
probe found its 256-byte target erased, but the original writer must not be
replayed. The reviewed distinct GD11 recovery has not run. The already
programmed prefix occupies the proposed early-record span, so no new early
hook may be installed there based on the pinned source calculation. Finish or
recover the current guarded v7 chain under its own identity first, or design
and verify a separate migration explicitly for the measured partial prefix.

## Evidence needed before calculator use

- Source-built early hook and complete regenerated package with exact hashes;
  no host-patched flash or absolute path dependency.
- Guest transfer of the early hook and durable stage carrier, then OS Reset
  RAM and first-Home execution of exactly one stage. A corrupted stage and an
  occupied or changed target must refuse without persistent flash changes.
- Guest GarbageCollect, Apps list, selected/idle icon, Reset RAM, and power
  cycle controls after each activation. Compare all active user records and
  signed images byte for byte.
- Fresh physical preflight, user-data exports, a one-use journal, and a
  supervised stage plan bound to the **current** calculator layout. Emulator
  success alone does not authorize migration of the physical partial install.

This document is a measured migration plan, not an installer or a successful
one-click validation.
