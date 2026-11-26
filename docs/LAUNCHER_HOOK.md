# OS 7.1.0.4421 launcher dispatch investigation

## Hardware anchor

On 2026-11-26, the calculator owner reported running `deliver/NATIVE.py` on a
physical TI-84 Evo with OS **7.1.0.4421** and seeing `NATIVE 42`. The owner
later ran the SmartPad probe described below: first `NATIVE 42`, then, after
quitting Python, opening and normally quitting SmartPad, `NATIVE 91` on the
second Python run. These are user reports, without photographs, a hardware
trace, or a memory dump. The first report supports the minimal native path;
the second supports execution through SmartPad's launcher callback. Neither
tests the graphical shell, larger payloads, or persistence.

## Firmware and runtime path

The supplied 7.1.0.4421 `.84b2` bundle (SHA-256
`86fe1b026bbea4538511f6b3241b19c77361dfb95259d0105c941a2459953a96`)
contains a secure image, one OS image, and eight auxiliary app images.
`evo-cli inspect` lists image 7 at package offset
`0x3c7e2c` and image 8 at `0x3f2bb4`. Their `0x40`-byte MCUboot headers are
followed by app records. In image 7, the first five words are:

| Field | Image 7 (Python) | Image 8 (Conics) |
| --- | --- | --- |
| Record address | `0x00647e6c` | `0x00672bf4` |
| App ID | `0xb6` | `0xb1` |
| Name pointer | `0x005bc1fe` (`Python`) | `0x005c64b3` (`Conics`) |
| First Thumb callback | `0x006526c1` | `0x006736d9` |
| Second Thumb callback | `0x006526cd` | `0x006736e5` |
| Third Thumb callback | `0x006526ed` | `0x006736e9` |

The OS image has a launcher routine at `0x0039f544`. Static Thumb disassembly
shows an index bound of 8, a literal pointer to `0x200a75c0`, a load of a
record pointer from that SRAM table, and a `blx` through the record's `+8`
callback at `0x0039f55c`. A second OS routine at `0x003a2ee0` reads the same
table and calls the record's `+16` callback. The literal table pointer appears
directly in the OS image at `0x0039f570` and `0x003a2f18`.

At the emulator home screen, the nine table words at `0x200a75c0` were:

```text
index  0           1          2          3          4
value  00000000    00672bf4   006278e0   0064264c   0061a718
       (none)      Conics     EasyData   Inequalz   PolyRoot

index  5           6          7          8
value  00621040    00647e6c   0063f808   00674390
       SysSolve    Python     Transfrm   SmartPad
```

A breakpoint on Python's first callback after selecting the Python tile
stopped at `0x006526c0`. Registers showed `r5=0x200a75c0`, `r4=6`,
`r0=0x00647e6c`, `r1=0x006526c1`, and `lr=0x0039f55f`. The return site
disassembled to `ldr r1,[r0,#8]; blx r1`. This ties the static table to an
actual tile selection in the guest firmware.

## Guest-delivered probe

[`payload/hook_probe.c`](../payload/hook_probe.c) builds to **40 bytes** of
Thumb code. It reads Python's table slot at `0x200a75d8`, checks that it still
contains the expected `0x00647e6c` record pointer, and changes it to the
existing Conics record `0x00672bf4`. The generated `HOOK.py` enters those
instructions through the same Python memory corruption path as `NATIVE.py`.
The probe returns the tagged Python integer 42 if the check passes. It does
not add an app record, modify flash, or install new code into the app system.

Run the end-to-end emulator check from this repository with Python 3,
Rust/Cargo, Arm GNU Toolchain, and sibling `../ti84evo-emu`:

```powershell
python tools/validate_launcher_hook.py
```

The validator checks the bundle's Python and Conics records, builds the probe,
provisions a fresh emulator, transfers `HOOK.py` through guest USB, runs it by
guest keys, quits the Python app, and selects its home tile again. It records a
baseline with no Conics callback, reads the table through GDB before and after
the native probe, and verifies that a fresh boot restores the original value.
Each run writes its screenshots, states, trace, and GDB reads to
`.build/launcher-hook-*/`.

The recorded [evidence excerpt](../evidence/launcher-hook.md) shows the guest
CPU's SRAM `str.w` into the table, `NATIVE 42` on the
[run screen](../evidence/launcher-hook-run.png),
the [home screen after exiting Python](../evidence/launcher-hook-home.png),
and a breakpoint at Conics' first callback when selecting the Python tile.
After a fresh boot, the Python slot is `0x00647e6c` again.

## RAM-owned record experiment

[`payload/launcher_ram_probe.S`](../payload/launcher_ram_probe.S) takes the
next step: it places a record with three tiny Thumb callbacks at offsets
`0x80` and `0x60` in its own Python `bytearray`, then redirects the Python
slot to that record. The 160-byte payload returned `NATIVE 42`, and the guest
instruction trace shows the table write. At the **Quit Python App?** prompt,
GDB showed the record and callbacks intact: the `+16` callback pointer was
`0x200f33d9`. During exit, the record and callback bytes were overwritten.
The same word became `0x00000003`. The firmware's callback dispatch at
`0x003a2ef8` then branched through it, leaving a stacked PC of
`0x00000002`. The CPU entered SecureFault (exception 7), and the secure
handler requested a system reset. No callback marker instruction ran. The
independent reproduction command is:

```powershell
python tools/validate_ram_record.py
```

The [reset evidence](../evidence/launcher-hook.md#ram-record-negative-probe)
and [logo screenshot](../evidence/launcher-ram-reset.png) record the failure.
A guest-write watchpoint found the overwrite at OS address `0x0044a16e`, a
word-copy routine called from `0x00392a35` during memory compaction. The
watchpoint is reproducible with [`src/bin/watch_guest_write.rs`](../src/bin/watch_guest_write.rs)
against the validator's saved pre-exit state. This establishes that a pointer
into the Python-owned buffer is not stable after exit. This failed probe is
emulator-only and **must not be sent to hardware**.

## Guarded callback outside the moving Python heap

The [next probe](../payload/launcher_static_probe.S) uses a 64-byte zeroed
region at `0x2009c780..0x2009c7bf` inside the Python app's RAM metadata. It
checks the original slot pointer and every candidate word before writing a
record and a tiny Thumb callback. The callback stores marker 91, then branches
to the original Python first callback. The record's other two callbacks are
the original firmware functions. A second run of the same program checks the
marker, restores the original table pointer, clears the 64-byte region, and
returns `NATIVE 91`.

The full emulator check is:

```powershell
python tools/validate_static_hook.py
```

It verified `NATIVE 42` on installation, no reset on Python exit, native
instructions at `0x2009c780` when selecting the Python home tile, normal
Python file-manager reentry, `NATIVE 91` on the second run, and restoration of
the original table entry. The [trace and screenshots](../evidence/launcher-static-hook.md)
record the sequence. The exact bytes are packaged as
an emulator-generated `STHOOK.py` under `.build/`. This first probe used the
Python tile.

This is still a **probe**, not a supported allocation scheme. The zeroed
region is within OS-owned metadata; the firmware has not identified it as a
reserved extension area. The guard checks its initial contents, but does not
prove that later OS behavior never uses it. No physical execution of this
launcher hook has been reported yet.

## SmartPad tile hook

The owner approved hijacking SmartPad as an alternative to adding a new tile.
The SmartPad record is `0x00674390` (ID `0xb8`, name pointer `0x005c64ba`),
with callbacks `0x006743d1`, `0x006743dd`, and `0x00674485`. Its dispatch
slot is `0x200a75e0` (index 8). The
[`payload/smartpad_hook.S`](../payload/smartpad_hook.S) variant preserves
SmartPad's second and third callbacks. Its first callback stores marker 91
and branches to SmartPad's original first callback.

Static disassembly clarifies the entry callback's narrow role. At
`0x006743d0`, SmartPad loads `0x200f1c38` and `0x2009c88c`, stores the latter
pointer at the former address, and returns. Its third callback at
`0x00674484` returns `0x2009c88c`. The second callback at `0x006743dc`
handles events and branches to SmartPad's UI code. Thus the marker trampoline
proves native dispatch but still hands control to SmartPad's own state and
event handling; it is not itself a shell loop. The meaning and lifetime of
these OS structures need more work before substituting native UI behavior.

`python tools/validate_smartpad_hook.py` passed with a fresh emulated guest:
the installer returned `NATIVE 42`, quitting Python caused no reset,
selecting SmartPad executed Thumb instructions at `0x2009c780`, and the
normal SmartPad start screen opened. The on-screen **QUIT** key returned to
the home grid. Reopening Python and rerunning the installer returned
`NATIVE 91`, restored `0x200a75e0` to `0x00674390`, and cleared the marker.
The [trace and screens](../evidence/smartpad-hook.md) record this. The exact
hardware test file is [`deliver/SPHOOK.py`](../deliver/SPHOOK.py); see the
[two-run test guide](HARDWARE_LAUNCH_TEST.md).

This is a firmware-specific, volatile hijack of SmartPad's **entry callback**.
It keeps SmartPad functional; it does not yet run a separate native shell UI
or arbitrary app files. The 64-byte RAM area used for the trampoline remains
an exploratory OS metadata space, not a documented extension slot.

The owner reported the expected two-run sequence on physical OS 7.1.0.4421:
`NATIVE 42` on installation, normal SmartPad entry and quit after leaving
Python, then `NATIVE 91` on cleanup. The second program returns 91 only when
the marker set by the installed Thumb callback is present. This is strong
behavioral evidence for hardware execution through SmartPad's tile, but no
hardware instruction trace or independent RAM inspection was captured. See
the [hardware report](../evidence/hardware-smartpad-report.md).

## Event callback probe

The next [emulator-only probe](../payload/smartpad_event_probe.S) leaves
SmartPad's first and third callbacks intact and wraps its event callback
instead. The 20-byte native wrapper reads the first word of the event record
pointed to by `r0`, saves it in the guarded SRAM area, then tail-calls the
original handler without changing `r0` or `r1`. Run
`python tools/validate_smartpad_event.py` to transfer the generated Python
program through guest USB, select SmartPad, and verify the wrapper's guest
instruction trace. It recorded event word `0x00000102`, kept SmartPad's
normal screen working, returned `NATIVE 92` on cleanup, and restored the
original launcher slot. A separate breakpoint on the original handler showed
that it receives an event pointer in `r0` and reads its first byte. The
[trace and screenshots](../evidence/smartpad-event.md) record this; the
complete event structure remains unknown.

A further [drawing probe](../payload/smartpad_draw_probe.S) chains the original
event handler and paints a 32-pixel blue line. A direct LCD framebuffer write
was later overwritten by the firmware's display copy at `0x00154f50`.
Writing the OS drawing buffer at `0x20073c14` instead produced a visible line
on the normal SmartPad screen in the emulator. The validator checks the source
buffer, first and last LCD pixels, `NATIVE 93` on cleanup, and the restored
slot. See the [drawing evidence](../evidence/smartpad-draw.md). The owner then
reported the expected [physical drawing test](HARDWARE_DRAW_TEST.md)
result: `NATIVE 42`, a blue line on the normal SmartPad screen, normal quit,
and `NATIVE 93`. This supports the drawing-buffer path on the tested device;
the [hardware report](../evidence/hardware-smartpad-draw-report.md) distinguishes
those observations from the emulator's instruction and memory traces.

## What this does not establish

This is a **volatile dispatch redirect of an existing tile**, not a separate
installed app or an added home-menu tile. After redirecting Python to Conics,
the emulator reaches Conics' first callback, but its screen remains in the
launcher with the title `PYTHON`; a working Conics app UI does not emerge from
this one-pointer change. Tile identity, rendering, lifecycle state, and the
other callback contracts still need to be mapped. The nine-entry table and
the `cmp r0,#8` bound also mean a tenth entry cannot be obtained by appending
one pointer.

The exact SRAM table address and callback dispatch form are supported by the
inspected 7.1.0.4421 firmware and emulator runtime. The hardware sequence
supports a SmartPad entry callback surviving Python exit, but the full callback
ABI and long-term stability of its OS RAM storage remain untested. The probe
writes a firmware-specific OS data address and can disrupt SmartPad until
reboot. `HOOK.py` is
intentionally generated under `.build/` and is **not** a hardware installation
artifact.

The later [native menu](NATIVE_HOME_SHELL.md) uses the SmartPad event callback,
and the [modular shell](MODULE_SHELL.md) stages independently archived native
apps in the emulator. Neither demonstrates automatic cold-boot installation,
a distinct tile, or a supported storage path for larger native programs.
