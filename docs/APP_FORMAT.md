# Evo native app carrier v1

The modular shell accepts nine independently transferable app slots,
`EVAPP1.8mp2` through `EVAPP9.8mp2`. Each is an OS 7.1 archived Python
module that holds **data**, not the app's execution engine. The module exports:

| Field | Meaning |
| --- | --- |
| `ABI = 1` | Version of this native app contract |
| `NAME` | 1–15 uppercase letters, digits or spaces for the menu |
| `DESC` | 1–15 uppercase letters, digits or spaces for the detail line |
| `CODE` | Raw position-independent ARM Thumb bytes, entry at offset zero |
| `CHECK` | `sum(CODE) & 65535` |

`tools/pack_native_app.py` compiles one freestanding C or `.S` source, checks
that `evo_entry` begins at offset zero and that the object has no relocations,
then emits MPY v5 bytecode with cache lookups and Unicode enabled, and wraps
it in the Evo OS 7.1 `.8mp2` type-18 container for Archive transfer. This is
the same MPY header feature set reported by the tested guest
(`sys.implementation.mpy == 773`). The module import only returns bytes and
metadata to the Python installer. SmartPad later calls `CODE` directly as
native ARM instructions, after Python exits.

The ABI calls `evo_entry(0, 0, 0)` using the ARM Thumb calling convention. Its
return value must be a tagged nonnegative small integer, `(n << 1) | 1`.
There is no libc or stable OS service table. The current shell copies the
native stage and all installed apps into guarded RAM at
`0x200ab000..0x200abfff`, places the catalog at `0x200abe80`, and validates
each code span and checksum before calling it. Up to nine slots fit, but the
**combined** code area is only 3,712 bytes; the current menu occupies 1,264
of those bytes. Larger games require a new storage and loading strategy.

The carrier gives a future TI-84 Plus CE converter a concrete output target:
produce ABI-1 ARM Thumb bytes and metadata, then emit an `EVAPPn.8mp2`
module. CE `.8xp`, `.8xv`, and `.b84` files are input formats for such a
converter, **not executable packages for this shell**. CE native programs
target the eZ80 instruction set and CE OS interfaces; a converter would need
source recompilation, instruction translation, or an emulator plus compatible
OS calls and graphics. Rewrapping the CE bytes would not make them run on the
Evo's ARM CPU. Future carrier versions can add assets, relocations, and a
documented native graphics/input API without pretending the current format
already supports those features.
