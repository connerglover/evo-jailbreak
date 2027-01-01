# EVOP SDK prototype

The packaged program format and callback ABI are version 1. Opt-in v2 RAM
List and AppVar write callbacks are separate emulator prototypes, not part of
the physical runner. These files are not a calculator release.

| SDK foundation | Current emulator result | Remaining work |
| --- | --- | --- |
| Reusable runner | The source-built v7 guest install and grouped follow-up boot a relocated runner; independent Archive carriers survive GarbageCollect and cold boot. | Hardware validation of v7. |
| ABI and format | Versioned `EVOP/1` container and callback table, CRC, bounds, fixed-RAM linked mode at `0x20173000`, writable globals, and error-to-Home handling. An exact 32 KiB image passed an emulator lifecycle check. | Future compatibility and hardware validation. |
| Libraries | RGB565 drawing, text, keys, ticks, Archive lookup, bounded typed RAM reads, one fixed-shape RAM AppVar read, opt-in bounded integer-list creation, append and replacement, and saved values through 1,020 bytes have emulator controls. Separate v2 callbacks update one guarded RAM List value or one AppVar byte. | General RAM variable writes, broader OS services, and hardware validation remain. |
| Lifecycle | Guest USB replaced one EVOP carrier under the same name, launched the new code after GarbageCollect, and restored EvoColor fallback after deletion. Desktop update/remove commands export the old carrier first; backup restore has fake USB controls. | OS App management actions and hardware validation. |
| Workflow | Project build, inspection, archived `.8py2` packaging, guarded USB send/update/remove/restore, menu packaging, emulator debugging, and a reproducible v7 offline installer ZIP. | Hardware send and debug instructions after controlled device validation. |

The [combined-runner EVOP/1 conformance gate](../docs/EVOP_ABI_COMBINED_GUEST.md)
checks a new linked program, malformed containers, error-to-Home handling,
GarbageCollect relaunch, and the exact 32 KiB image limit on copied emulator
flash. It does not exercise the physical runner.

The desktop USB installer checks and resumes guarded GCFIXD stages, then
transfers archived GCFIXC modules. Its v7 package passed 41 guest stages,
four refusal controls, status boundaries, five wrapper transfers, compact
postflights, and EVOP save/GC checks. An on-calculator installer that
resumes itself after Reset RAM remains a separate prototype; see
[the installer status](../docs/ONE_CLICK_INSTALLER.md).

The newer [authenticated first-Home emulator control](../docs/TERMINAL_AUTH32_GUEST_ACTIVATION.md)
guest-installed the 32 KiB fallback, matching journal, and corrected main hook.
After terminal intent was staged, first Home activated the main hook with one
guarded four-byte Archive write. Its [postflight](../docs/TERMINAL_AUTH32_GUEST_ACTIVATION.md)
passed GarbageCollect, the Apps list, distinct stable icon states, and Reset
RAM. Installation still used host-driven stages; an autonomous calculator-side
controller and physical validation remain open.

An opt-in [bounded integer-list helper](../docs/EVOP_RAM_CREATE.md) creates a
new named RAM list on OS 7.1.0.4421. In the disposable emulator, creation on
an Up callback followed by `EVO_PROGRAM_EXIT` in that same callback preserved
Home exit, relaunch, native export, GarbageCollect, and recreation after Reset
RAM. Continuing the callback after creation left a stale key event in the
earlier control; see [the lifecycle tests](../docs/EVOP_RAM_LIFECYCLE.md).
Other variable types and calculator hardware are untested. An opt-in
[v3 EVWR guest control](../docs/EVOP_V3_EVWR_GUEST.md) guards one List token or
one `EzDcSave` AppVar byte with a full expected-body comparison. It is
emulator-only and is not in the packaged runner. The packaged v1
`write_var` callback remains null. Separate opt-in v2 prototypes cover a
[guarded RAM List value](../docs/EVOP_V2_WRITE_VAR.md), a
[fixed RAM AppVar byte](../docs/EVOP_V2_APPVAR_BYTE.md), and a
[bounded AppVar payload offset](../docs/EVOP_V2_APPVAR_OFFSET.md) in the emulator.
The [write service boundary](../docs/EVOP_WRITE_VAR_POLICY.md) lists the
supported opt-in RAM list operations and the checks required before a general
callback can be enabled.

The separate [bounded RAM AppVar read](../docs/EVOP_RAM_APPVAR_READ.md)
recognizes only the 492-byte `EzDcSave` shape. It passed a native-export
comparison, GarbageCollect relaunch, and missing-after-Reset-RAM control in
the emulator. It does not enable the v1 `read_var` callback.

The separate [RAM list update helper](../docs/EVOP_RAM_LIST_REPLACE.md)
changes 1–8 existing integer values without allocating a new object. Its
expected-value and fixed-shape guards passed disposable emulator controls.

The optional [carrier registry](../docs/EVOP_REGISTRY.md) packages titles,
selected and idle icon art, and colors for up to 64 archived EVOP/1 programs.
The source-built menu retains its legacy listing when no registry is installed.
Independent Home tiles need further [launcher capacity checks](../docs/EVOP_HOME_TILE_CAPACITY.md).

## Goal workflow

For the remaining GC, icon, and SDK work, use parallel agents for independent
implementation and review: one owns emulator GC and Home-icon regression
checks, one owns installer and recovery, one owns SDK libraries and lifecycle,
and one reviews guards and evidence. Give each agent separate files or a
separate checkout. Each agent commits a verified checkpoint; the primary
agent integrates the results, runs the combined controls, and commits again.
Keep emulator results separate from calculator results. Calculator flash
stages require a fresh device preflight and explicit hardware test plan.

The SDK downloads the pinned `evo_usb_py` client on first package or transfer
and verifies its SHA-256; it rejects altered cached bytes. USB transfer needs
`pyserial==3.5` in the SDK Python environment or the local USB virtual
environment. The staged hardware installer also needs Pillow for screenshot
guards. Offline build and emulator commands do not need serial access. The
v5 installer stage files are generated under ignored `.build` and remain
bound to the measured source fixture; a fresh checkout cannot install that
hardware upgrade from source alone yet.

To preserve the measured installer files locally, run
`python tools/package_evo_sdk_release.py`. It creates
`.build/evo-sdk-release-v5.zip` with 56 stage, wrapper, probe, manifest, and
screen-reference files. `python tools/validate_evo_sdk_release.py` checks a
clean extraction and a repeat build; `python tools/package_evo_sdk_release.py
--verify .build/evo-sdk-release-v5.zip` checks its SHA-256 index. Extract the
zip into the root of a checkout containing these tools before an offline
installer check. The zip omits OS images, flash fixtures, user backups, and
the USB client. It has not been transferred to a calculator.
The offline installer also accepts a copied package pair via
`--stages <directory> --bundle <directory>`; it verifies the stage scripts,
wrappers, and probes inside those directories. Hardware screenshot references
still come from the checkout. `tools/validate_resident_package_path.py`
checks relocated packages and rejects changed or escaping files without USB.

The newer [v6 local candidate](../docs/V6_PACKAGE.md) includes the per-draw
icon fix, the relocated runner, 41 guarded stages, five archived follow-up
records, and read-only probes. Its 61-file ZIP passed a reproducible offline
build, corrupt-file rejection, guest installation, GarbageCollect, Apps-list,
Reset RAM, and icon-focus controls. The exact build requires two ignored,
SHA-pinned emulator flash inputs. V6 hardware probe, install, and transfer
modes are disabled until the current calculator layout and backups are
rechecked; no v6 stage has run on hardware.

The [v7 emulator candidate](../docs/V7_PACKAGE.md) adds a full-module gate
and checkpoint-first transfer order. Guest Reset RAM after each of its five
wrapper transfers waited until the final module before activating the runner.
Its package, GC, Apps-list, and icon checks passed; it has no hardware mode.
The [explicit-input v7 release](../docs/V7_PORTABLE_RELEASE.md) now has a
clean relocated-checkout replay. It needs the owner-preserved, SHA-pinned
Archive fixtures and authorized OS bundle; stock firmware alone does not
recreate the measured user Archive. The replay produced the same portable ZIP
without depending on earlier ignored build-directory paths.

The current custom icon's selected and idle colors, and the two-PNG palette
builder, are described in [the icon guide](../docs/ICONS.md). The runner shares EvoColor's Home tile;
it does not create a new tile or icon for each transferred carrier.
Selecting EvoColor in the emulator Apps list shows `ERROR: VARIABLE`
(`Variable cannot be moved either to or from Archive.`) without resetting.
Selecting stock SmartPad produces the same screen, so this appears to be the
OS's ordinary response to trying to archive an App. In a disposable emulator
copy, `Del` on EvoColor opened the same confirmation prompt as stock SmartPad.
Confirming it removed EvoColor from the live Apps list, but changed no Archive
bytes or signed images; a cold boot registered its Home tile again
(`tools/probe_app_list_delete.py`). Removing an EVOP carrier through the SDK
still requires `evo_sdk.py remove <project> --delete`, which exports a backup
before deleting that archived variable. The Apps-list delete result has not
been tested on hardware.

## Build

```powershell
python tools/build_evo_program.py sdk/examples/color_toggle.c --output .build/color_toggle.evop --transfer-script .build/COLTOG.py
python tools/build_evo_program.py --inspect .build/color_toggle.evop
```

`COLTOG.py` is a comment-only Python carrier. WebTILP can archive it as a
Python variable. The runner scans active Archive records each time its App
tile opens. It chooses the newest valid `#EVOP1` carrier; a damaged newer
carrier is skipped. The carrier can be removed as an ordinary Python
variable. Never transfer this prototype to a calculator until the guarded
runner installer and hardware preflight are complete.

## Program menu

Build the shared-tile picker after building the programs you want to install:

```powershell
python tools/evo_sdk.py menu .build/menu
```

This creates `EVOMENU.evop`, `EVOMENU.py`, and the archived transfer file
`EVOMENU.8py2`. Send each program with `evo_sdk.py send <project> --transfer`,
then send the picker with:

```powershell
python tools/evo_sdk.py menu .build/menu --transfer --port COM4
```

The command checks OS `7.1.0.4421`, refuses an existing `EVOMENU`, and verifies
the Archive copy by exporting it. To replace an existing picker, use `--update`
instead of `--transfer`; that path saves a checked backup before replacement.
Without either flag, the menu command builds and verifies files locally and
does not open USB. With a runner built from
the current source, later program transfers do not displace the menu. Open EvoColor's
shared Home tile. `Down` moves to the next program, `Up` opens the selected
program, and `Y=` exits. The menu lists the newest 64 active program carriers.
When adding or updating a program, reopen the tile to refresh the menu's
Archive scan. Removing the menu leaves the runner's newest-program fallback
intact. The older v3 USB package still requires retransferring `EVOMENU.py`
last; the v4 package includes menu preference.

The picker is an EVOP program, not a change to GCBOOT. It validates the chosen
container and copies its load image into the runner's normal execution slot
through a small RAM trampoline. The menu was transferred with two independent
programs; both opened and exited before and after guest GarbageCollect on
disposable emulator flash. A corrupt selected carrier was rejected, and the
menu reopened a valid program after being retransferred
(`tools/validate_evop_menu.py`). A disposable runner fixture also kept the
menu selected when `LATER` was transferred afterward. Its scratch at
`0x20162000` and `0x20162100` and the runner's container buffer are internal
to this example, not part of the public EVOP ABI. Hardware behavior remains
unverified.

EVOP images contain no runtime relocations. The default builder accepts a
relocation-free object. Add `--linked` to resolve references to strings,
constants, and writable globals at the runner's fixed RAM address
(`0x20173000`):

The older `0x20170040` execution slot overlapped resident recovery code at
`0x20171000`. A 4,708-byte no-write program reset on `Y=` there. The relocated
`0x20173000` runner exited both 3,108-byte and 4,708-byte controls without a
reset (`tools/probe_evop_size_collision.py`). The new slot and runner were
first tested on a host-patched disposable resident fixture. A guarded v5
upgrade later installed the relocated runner through guest USB/Python and
passed emulator postflight checks. No v5 upgrade has run on hardware. Rebuild
EVOP carriers for this slot before testing them with the relocated runner.

```powershell
python tools/build_evo_program.py sdk/examples/archive_linked.c --linked --output .build/archive_linked.evop --transfer-script .build/ARLINK.py
```

The linked mode includes initialized and zero-filled mutable data after code
in the same load image. The runner copies the image at each tile launch, so
globals persist between callbacks and reset on relaunch. The builder checks
that no allocatable section was omitted and that BSS bytes are zero. The
`stateful_counter.c` example rendered cyan at launch, red and green after
successive Up keys, then cyan again after relaunch in the emulator. There is
still no C runtime initialization, constructor support, heap, or thread-local
storage. `tools/validate_evop_linker.py` also checks rejection of an orphan
allocatable section and an image whose BSS pushes it beyond 32 KiB.
`tools/validate_evop_max_image.py --installed-flash <post-GC flash>` built an
exact 32,768-byte image and refused an oversized one. On the installed-hook
emulator fixture, the maximum image launched, retained its last BSS byte
across callbacks, exited to Home, relaunched after cold boot, and relaunched
after GarbageCollect with signed images unchanged
(`.build/evop-max-image-lzas7rqh/`). This is emulator evidence only.
Linked builds now include weak freestanding implementations of `memcpy`,
`memmove`, `memset`, `memcmp`, and `strlen` from `sdk/evo_runtime.c`. A project
can override them with its own definitions. The guest `runtime_memory.c`
example checked copying, overlapping moves in both directions, comparisons,
clearing, and string length, then exited to Home. Evidence:
`tools/validate_evop_runtime.py`, `.build/evop-runtime-92k1wl37/`.
`archive_probe.c` shows the default mode's local-string pattern;
`archive_linked.c` uses a string literal. Both reached the expected screen
after guest GarbageCollect in the emulator.

### Experimental Archive append

Add `"libraries": ["archive_write"]` to a project manifest and build with
`--linked` to opt into `evo_archive_append_python_experimental`. The example
project is [`examples/archive_append_project`](examples/archive_append_project):

```powershell
Copy-Item -Recurse sdk/examples/archive_append_project .build/WRSAPI
python tools/evo_sdk.py build .build/WRSAPI --linked
```

The helper appends one type-15 archived Python variable. It accepts a 1–8
uppercase-letter name and 1–576 CRLF source bytes with no NUL; the encoded
record must be word aligned. It returns `1` for an append, `0` when the exact
active record already exists, and a negative result for invalid input,
unsupported layout, name conflict, or a flash-write failure. It never replaces
or retires an active record. The caller must use the foreground App callback;
this helper is separate from the null `write_var` EVOP ABI callback.

The disposable emulator control wrote two distinct records from one linked
program, rejected a conflicting name and malformed input, reopened without
another Archive write after a cold boot, and preserved all active payloads
through OS GarbageCollect. Both records remained in the OS USB directory and
the program reopened after a post-GC cold boot
(`tools/validate_evop_archive_append.py`, `.build/evop-archive-api-1byfy7c0/`).
This helper has no hardware validation, does not update saved data, and is
not yet a general `write_var` service.

`tools/validate_evop_archive_resume.py` starts from host-prepared partial
flash states. The App completed exact data and header prefixes, including a
fully staged header awaiting its final magic word. It rejected an out-of-order
header tail and occupied or non-prefix words without changing Archive.
These controls exercise recovery checks, not an actual power interruption
inside the flash service (`.build/evop-archive-resume-zcoi4hjt/`).

`evo_archive_replace_python_experimental` accepts the exact old and new names
and source bytes. It verifies the old active record, appends and verifies the
new record if needed, then retires the old status byte. A retry after the new
append completes the retirement; a retry after retirement returns
`EVO_ARCHIVE_ALREADY_PRESENT`. The names must differ. The
[`archive_replace_project`](examples/archive_replace_project) example stages
both records before switching, so the validator can simulate an interruption:

```powershell
python tools/validate_evop_archive_replace.py
```

On disposable guest flash, both active records survived cold boot and OS
GarbageCollect. After that move, the replacement call changed only the old
status byte. A completed retry changed no Archive bytes, and a second
GarbageCollect left only the new record in the OS directory
(`.build/evop-archive-replace-9ipqsj5u/`). This tests a pause between complete
records, not power loss during a flash write. It remains emulator-only, uses
two distinct variable names, and does not provide a general `write_var` ABI.

### Experimental saved bytes

Add `"libraries": ["archive_save"]` to a linked EVOP project and include
[`evo_save.h`](evo_save.h). `evo_save_read` and `evo_save_write` provide a
bounded 0–255 byte value. A 1–7 letter uppercase base name becomes two
archived Python variables ending in `A` and `B`. Each version stores a
sequence, length, CRC-32, and hex payload in a comment-only record. Writes
append and verify the new slot before retiring the old one; reads choose the
newer valid slot. An interrupted state with both slots active can be read
and settled on the next write. Both calls are for foreground App callbacks.

The [`archive_save_project`](examples/archive_save_project) example writes a
one-byte value, changes it with Up and Down, and displays the saved state.
`python tools/validate_evop_save.py` builds a host-patched disposable runner
fixture and checks a cold boot, two GarbageCollect passes, an interrupted
two-active state, another update, the OS directory, and signed-image bytes.
The one-byte regression passed on the current runner in
`.build/evop-save-f1uqoy3u/`. A 255-byte value passed the first write, cold
read, two-slot update, GarbageCollect, post-GC read and update, while a
256-byte write was refused (`tools/validate_evop_save_max.py`,
`.build/evop-save-max-oowr0mos/`). The interruption is staged between complete
records; flash-write interruption, hardware use, and values above 255 bytes
remain unverified. This library is not the optional
`write_var` ABI callback.

For a multi-file program, replace the project's `source` setting with a
`sources` array of 1–32 distinct paths inside the project, then build with
`--linked`. The list may contain C and assembly source files. The example at
[`examples/multi_file`](examples/multi_file) links `main.c` and `palette.c`:

```powershell
Copy-Item -Recurse sdk/examples/multi_file .build/MULTIAPP
python tools/evo_sdk.py build .build/MULTIAPP --linked
python tools/evo_sdk.py package .build/MULTIAPP
```

The build resolves calls and writable globals across source files, rejects
missing or escaping project paths, and still enforces the 32 KiB image limit.
`tools/validate_evop_multifile.py` copied the example into `.build`, then
observed cyan, red, and green on successive guest callbacks, a clean exit,
and cyan again after relaunch. A separate guest GarbageCollect preserved all
20 active records and signed images; the compacted `MULTIAPP` carrier reopened
with its cyan launch screen. Evidence:
`.build/evop-multifile-8ixyrtpo/`,
`.build/resident-gc-final-gc-05j3dxzy/`. These are emulator results.

`evo_draw_text_n()` draws up to 256 supplied ASCII bytes at scale 1–4 with
optional background fill. It supports uppercase letters, digits, common
punctuation, lowercase mapped to uppercase, and newlines. The font is part of
the program and needs no OS text call. The linked `text_panel.c` example
rendered two lines and clipped text at the framebuffer edge in the emulator:

```powershell
python tools/build_evo_program.py sdk/examples/text_panel.c --linked --output .build/text_panel.evop --transfer-script .build/TEXTPNL.py
python tools/emulate_evop.py .build/TEXTPNL.py --name TEXTPNL --installed-flash <guest-installed-runner.flash>
```

## Container

All integers are little-endian. The 32-byte header is followed by Thumb
image bytes, including linked writable data:

| Offset | Type | Value |
| --- | --- | --- |
| 0 | 4 bytes | `EVOP` |
| 4 | `u16` | major version `1` |
| 6 | `u16` | minor version `0` |
| 8 | `u32` | header length `32` |
| 12 | `u32` | load-image length, 2 to 32,768 bytes, including linked data |
| 16 | `u32` | separately allocated BSS length `0` in version 1 |
| 20 | `u32` | entry offset `0` |
| 24 | `u32` | CRC-32 of the load-image bytes |
| 28 | `u32` | flags `0` |

The transfer script begins with `#EVOP1`, then `#`-prefixed lines of lowercase
hex. The default builder rejects object relocations; linked mode resolves
references and rejects relocations in the final image. Both require
`evo_entry` at image offset zero. The runner checks the header and CRC before
copying the image to RAM.

## Callback ABI

Include [evo_program.h](evo_program.h). `evo_entry(api, event, out)` receives
an API table, the raw App event, and the OS output pointer. A nonzero
`event[0]` starts the program; later events include the key token in
`event[2..3]`. Return `EVO_PROGRAM_CONTINUE` to keep running or
`EVO_PROGRAM_EXIT` to return Home. A negative error return also returns Home
without passing the error to the OS; an emulator example confirmed the tile
can reopen afterward. The API table's size and magic must be checked before
use.

Version 1 provides a 320 × 240 RGB565 framebuffer, rectangle and transparent
sprite helpers, key-token decoding, and a SysTick-based timer. A linked sprite
example rendered the expected clipped source colors in the emulator.
`evo_archive_info()` returns an active Archive variable's byte length and OS
type ID. `evo_archive_read_at()` copies a bounded slice, returning zero at
the end of the record. `evo_archive_read_raw()` copies the whole record and
leaves the destination unchanged when the buffer is too small. Offsets include
the type-specific data header. Names use 1–8 characters: an initial uppercase
letter followed by uppercase letters, digits, or underscores. The
`archive_probe.c` example read
the synthetic fixture's `APPIMG` before and after emulator GarbageCollect;
`timer_probe.c` confirmed a nonzero tick count after boot. The optional
`read_var` and `write_var` callbacks still return `EVO_PROGRAM_UNAVAILABLE`.
The runner owns its code and API RAM;
programs may write their linked globals and framebuffer, but must not write
outside those regions. Globals are retained between events only until the tile
closes. No general heap, general C library, or OS service ABI is promised yet.

The linked `archive_stream.c` example read the 1,536-byte `APPIMG` record
through a four-byte buffer, checked its type, end-of-record and error results,
and drew green before and after guest GarbageCollect. Evidence:
`.build/evop-emulate-nirc0nzb/` and `.build/evop-emulate-iywtp1pa/`. Archive
pointers are used only within one callback; record locations can change after
GarbageCollect. The linked `archive_names.c` example read guest-transferred `TEST1` and
`TEST_2` Python variables in the emulator. Their raw data started with an
eight-byte Archive prefix before the Python-specific header. The example
also checked invalid leading digits and a destination buffer that is too
small. This helper reads Archive flash only; it cannot read RAM variables.

`evo_archive_record_at(index, &record)` enumerates active records with those
representable names, from the highest Archive address downward. It returns
`1` on success, `EVO_PROGRAM_UNAVAILABLE` after the last entry, and
`EVO_PROGRAM_BAD_ARGUMENT` for invalid arguments. Each result supplies the
name, OS type ID, and raw byte size. Restart the scan after GarbageCollect;
record order and addresses can change. The `archive_directory.c` example
found active `APPIMG`, `MULTIAPP`, and `GCFIXC`, skipped retired `GCFIXD`,
and drew green before and after guest compaction. Evidence:
`.build/evop-emulate-hjib0i14/` and `.build/evop-emulate-hy10svpk/`.

A stock-emulator transfer located a RAM Python script at two heap addresses,
while the OS's live object table referenced one copy. Python startup moved
the object again. `evo_ram_python_source(name, destination, capacity)` follows
that table to copy the source bytes of a **RAM** Python variable of OS type 15.
Pass a null destination and zero capacity to query its length. Missing,
archived, or malformed entries return `EVO_PROGRAM_UNAVAILABLE`; an undersized
destination returns `EVO_PROGRAM_BAD_ARGUMENT` without being written. This
helper reads no flash and supports only OS `7.1.0.4421`. A guest EVOP App drew
red before `LOADMOD` was transferred to RAM and green afterward; an archived
`EVMOD`, a missing name, a lowercase name, and an undersized buffer were
rejected (`tools/probe_evop_ram_read.py`,
`.build/evop-ram-read-800pm5gx/`). The general `read_var` and `write_var`
callbacks remain unavailable, and the RAM helper has not run on hardware.

`evo_ram_list_tokens(name, destination, capacity, elements_out)` reads the
OS's raw expression-token stream for a named **RAM** list. Names are 1–5
characters: an initial uppercase letter, then uppercase letters, digits, or
underscores. A null
destination with zero capacity queries the token count; capacity and return
value count `uint16_t` tokens, not bytes. The optional `elements_out` reports
the list's element count. The helper checks the live OS object table, list
metadata, RAM bounds, and stream delimiters before copying. An undersized
buffer is left untouched. Tokens are stored in OS order and require separate
decoding before treating them as numbers. This read-only helper supports only
OS 7.1.0.4421 and has emulator evidence only. The general `read_var` and
`write_var` callbacks remain unavailable.

`evo_ram_read_typed()` combines bounded reads for RAM Python source (type 15)
and list token bytes (type 1), with an 8 KiB cap and a size-query mode. The
linked v5 emulator control checked both types and rejected short or unaligned
buffers without writing them. See [typed RAM reads](../docs/EVOP_RAM_TYPED.md).
It does not implement the runner's general `read_var` callback or a RAM write.

### Opt-in RAM integer lists

`evo_ram_create_small_int_list(name, values, length)` creates a named RAM list
with 1–8 integer elements from 0 through 999. Names must be exactly five
uppercase letters. It returns the element count when it creates the list, `0`
when the identical list already exists, or a negative value for invalid input
or a refused OS layout or name collision. The narrower
`evo_ram_create_list3_small()` handles three values from 0 through 99. Both
helpers are pinned to OS 7.1.0.4421 and are separate from the null
`write_var` ABI callback.

In the emulator-tested lifecycle, an App invokes creation from an Up callback
and returns `EVO_PROGRAM_EXIT` **in that same callback when creation succeeds**.
A second launch finds the existing list, receives Up and `Y=` normally, and
returns Home. The list's native USB export matched a stock-created list;
GarbageCollect preserved it, while Reset RAM removed it and the App recreated
it on the next launch. The public helper's independent two-element test is
`tools/validate_evop_ram_list_unbroken.py`; the three-element trial and
GC/Reset RAM continuation are `tools/validate_evop_ram_create_exit.py` and
`tools/validate_evop_ram_create_gc_reset.py`. See
[the lifecycle evidence](../docs/EVOP_RAM_LIFECYCLE.md). These tests used only
disposable emulator flash. Other list shapes, variable types, and hardware
behavior are untested.

## New project

```powershell
python tools/evo_sdk.py init .build/DEMOAPP --name DEMOAPP
python tools/evo_sdk.py build .build/DEMOAPP --linked
python tools/evo_sdk.py package .build/DEMOAPP
python tools/evo_sdk.py send .build/DEMOAPP
python tools/evo_sdk.py inspect .build/DEMOAPP/build/DEMOAPP.evop
python tools/evo_sdk.py emulate .build/DEMOAPP
```

`build` writes a container and a Python carrier. `package` verifies the pair
and writes an archived type-15 `.8py2` file for WebTILP; it does not contact a
calculator. Guest USB transfer of this exact wrapper opened the example in
the v4 runner (`.build/evop-package-bly2caaa/summary.json`). `emulate` transfers
that carrier to disposable flash, boots the runner, opens the App tile, and
saves a screenshot and emulator state under `.build/`. Pass `--break-entry`
to stop at RAM entry `0x20173000` for instruction debugging, or
`--installed-flash <path>` to use a guest-installed runner fixture. The
underlying `tools/emulate_evop.py` command also accepts a carrier directly.

`send` checks the package offline by default. After the runner is validated
on the calculator, `send <project> --transfer --port COM4` checks OS
7.1.0.4421 and refuses an existing variable of the same name before sending
the `.8py2` file to Archive. It exports the new variable and compares the
stored source with the package. A fake USB control verified the wrong-OS and
duplicate guards without connecting a calculator
(`tools/validate_evop_send.py`). Real-device send remains untested.

`update <project>`, `remove <project>`, and `restore <backup> --name NAME`
also inspect offline by default.
Use `update <project> --transfer --port COM4` to replace a same-name EVOP
carrier, or `remove <project> --delete --port COM4` to delete it. Both require
one archived type-15 variable, export and validate its existing EVOP contents,
and save that export in a local journal before changing the device. `update`
does nothing when the built carrier is already installed. A transfer whose
result is uncertain stops for inspection; it does not retry or roll back
automatically. Guest USB replacement, deletion, and the updated carrier after
GarbageCollect passed in disposable emulator images
(`.build/evop-lifecycle-yi0c_5uv/` and
`.build/resident-gc-final-gc-bwul7tzg/`). The desktop guards passed a fake
USB control (`tools/validate_evop_lifecycle_usb.py`). No update or delete
command has run on the physical calculator.

After a removal or a valid replacement, the journal's `NAME-before.8py2`
can be restored with `restore <backup.8py2> --name NAME --transfer --port COM4`.
The command checks the backup's checksum, EVOP body, variable name, and OS;
if a valid carrier already exists, it exports that carrier before replacing
it. It exports and compares the restored carrier afterward. An identical
restore makes no Archive write. A malformed current carrier or uncertain
transfer stops for inspection. Fake USB controls cover these guards; restore
has not run on hardware. A guest USB restore of the saved carrier after
deletion reopened the prior program in disposable emulator flash
(`tools/validate_evop_update_remove.py`, `.build/evop-lifecycle-ewwsx4zm/`).
That guest control verifies the Archive and runner behavior; the desktop
restore command itself has fake USB validation only.

## Emulator check

```powershell
python tools/probe_evop_runner.py
```

The check builds a movable runner on synthetic flash, transfers two programs
through guest USB, verifies launch and key events, removes the newer program,
and tests two GarbageCollect cycles and fallback to EvoColor. The guarded guest-installed
runner is exercised by `tools/validate_gc_sdk16.py`,
`tools/probe_evop_runner.py --installed-flash <path>`, and
`tools/validate_gc_sdk_reset.py`. See their generated `summary.json` files for
exact evidence. Physical validation remains separate.

For an Archive layout closer to the calculator, `tools/build_physical_export_fixture.py`
transfers the ten saved user exports into disposable emulator flash and checks
the known header fingerprints and payload hashes. The six exploit records are
then copied from the validated emulator fixture. On this reconstruction,
`tools/validate_gc_sdk16.py --source-flash <path> --install-only` completed all
six guest install stages, and `tools/validate_gc_physical_exports.py <installed-flash>`
completed two guest GarbageCollect cycles. The compacted image also passed
the Apps list and selected/idle icon checks. The second cycle followed a guest
USB deletion of one exported Image variable through the `evo-jailbreak`
emulator sender's `--delete-native` mode; no host flash status edit was needed.
Guest USB removal of the EVOP carrier after both compactions restored the
EvoColor fallback.
See `docs/HARDWARE.md` for the
evidence paths and limits.
