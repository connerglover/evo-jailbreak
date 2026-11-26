# OS 7.1.0.4421 launcher dispatch investigation

## Hardware anchor

On 2026-11-26, the calculator owner reported running `deliver/NATIVE.py` on a
physical TI-84 Evo with OS **7.1.0.4421** and seeing `NATIVE 42`. This is a
user-reported smoke test of the minimal native execution path. We did not
receive a photograph, trace, or hardware memory dump. The launcher probe below
was run **only in the emulator**; do not treat the hardware report as a test of
the launcher hook, the graphical shell, larger payloads, or persistence.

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
instruction trace shows the table write. On confirming **Quit Python App?**,
the emulator requested a system reset before any of the callback marker
instructions ran. The independent reproduction command is:

```powershell
python tools/validate_ram_record.py
```

The [reset evidence](../evidence/launcher-hook.md#ram-record-negative-probe)
and [logo screenshot](../evidence/launcher-ram-reset.png) record the failure.
It is not yet clear whether Python freed or reused the `bytearray`, the app
framework rejected a RAM record, or an additional callback/metadata rule was
violated. This probe is emulator-only and **must not be sent to hardware**.

## What this does not establish

This is a **volatile dispatch redirect of an existing tile**, not a separate
installed app or an added home-menu tile. After redirecting Python to Conics,
the emulator reaches Conics' first callback, but its screen remains in the
launcher with the title `PYTHON`; a working Conics app UI does not emerge from
this one-pointer change. Tile identity, rendering, lifecycle state, and the
other callback contracts still need to be mapped. The nine-entry table and
the `cmp r0,#8` bound also mean a tenth entry cannot be obtained by appending
one pointer.

No hook code has run on physical hardware. The exact SRAM table address and
callback dispatch form are supported by the inspected 7.1.0.4421 firmware
and emulator runtime; the full callback ABI and behavior after a real hardware
Python exit remain untested. The probe writes a firmware-specific OS data
address and can disrupt the Python tile until reboot. `HOOK.py` is
intentionally generated under `.build/` and is **not** a hardware installation
artifact.

The next engineering step is to trace how home tiles are built and how their
identity and callback state relate to this table, then find a supported
memory lifetime for a record and payload outside the Python session. A
distinct tile or persistent app would require additional registration or
firmware changes; neither is demonstrated here.
