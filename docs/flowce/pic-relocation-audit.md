---
title: FlowEVO position independent RAM audit
sidebar_position: 27
---

# Position independent RAM audit

The [OS allocated stack trial](os-owned-stack-trial.md) removed one unowned
stack range. The large image still writes `.data` and `.bss` over a live OS
object. This audit tests a compiler and linker route for moving mutable
FlowEVO data into an OS allocated block while code stays in Archive XIP.
It is an **emulator and ELF diagnostic**, not a new installer.

## Small CPU proof

Arm GNU Toolchain 14.2.1 compiled a 32-byte Thumb function with
`-fPIC -msingle-pic-base -mpic-register=r9`. Its two `R_ARM_RELATIVE` GOT
words initially pointed to data linked at `0x200ab000`. The validator copied
the 24-byte initialized image to `0x20130000`, adjusted those two GOT words,
set `r9` to the new base, and entered the function in the Evo guest CPU via
GDB. The function returned **12** from `7 + 5`; its writable variable at
`0x20130098` became **5**. The guest CPU reached the Home return breakpoint.
The result and firmware bundle digest are in the [sample report](../../demo/flowce/evidence/flowevo-pic-sample.json).

This proves that the compiled `r9` data access works at a relocated address
in the emulator. GDB inserted the bytes and registers; no calculator file,
Python program, SmartPad callback, OS allocation, or physical device
executed this particular sample.

## Full source link audit

The pinned standard FlowCE v2.4 overlay compiled **192/192** upstream
FlowCE/Giac/ustl/tommath units with the same PIC flags. Eleven current
platform shim units also compiled. The diagnostic PIE link of **206**
objects succeeded. The linked sections were 1,862,800 bytes of `.text`,
59,552 bytes of `.data`, 144 bytes of `.dynamic`, and 44,064 bytes of `.bss`.
These counts are for the diagnostic profile, which still includes placeholder
services and fixed-address startup code. See the [link report](../../demo/flowce/evidence/flowevo-pic-link.json).

The ELF has **7,997 `R_ARM_RELATIVE`** and **3 `R_ARM_ABS32`** dynamic
relocations. Of the relative relocations, **41** words inside `.text` point
to `.data` and **38** point to `.bss`. All sampled owners of these 79 sites
are linked Newlib routines such as `malloc`, `_malloc_r`, `strtod`, and
standard I/O. The three absolute sites are also Newlib finalization
references. Newlib is precompiled without the tested `r9` mode. Those
flash-resident words still require rewriting if RAM moves. The PIE link is
therefore **not a relocatable Archive image**. Another 209 `.text` words
point to `.text`; an Archive placement change also requires resolving those
code pointers. The file format and launcher need a way to handle both
classes before guest delivery.

The toolchain's Newlib nano variant reduced the flash-to-RAM relative sites
to **60** but left **3 absolute sites** and added one jump-slot relocation.
It therefore does not solve the XIP relocation problem; its runtime behavior
also needs separate parity checks. The [nano link report](../../demo/flowce/evidence/flowevo-pic-nano.json)
records that trial.

### Rebuilt PIC Newlib trial

Newlib **4.4.0.20231231** was built from its
[official source archive](https://sourceware.org/newlib/download.html) with
the same Cortex-M33 and `r9` PIC flags as the FlowCE units. The pinned
source archive SHA-256 is
`0c166a39e1bf0951dfafcd68949fe0e4b6d3658081d6282f39aeefc6310f2f13`.
The link used those rebuilt `libc.a` and `libm.a` archives, disabled default
libraries, and checked its link map contained no stock Newlib members.

The resulting diagnostic ELF linked with **7,760 `R_ARM_RELATIVE` records
and no other dynamic relocation types**. Its relocation audit found **zero
flash words pointing to movable `.data`, `.dynamic`, or `.bss`**. The 27
flash-to-flash pointer records still require an Archive placement strategy.
The RAM initialization sections total 59,764 bytes and `.bss` is 44,232
bytes. The [committed link report](../../demo/flowce/evidence/flowevo-pic-newlib.json)
contains the archive and ELF hashes, section sizes, and relocation counts.

The separate [PIC Newlib guest trial](pic-guest-trial.md) ran a related
diagnostic image through Archive and SmartPad with data at its linked fixed
address. The later [OS allocated data trial](pic-owned-data-trial.md) moved
the diagnostic's initialized data and `.bss`, but the 104,000-byte full link
profile measured here is a different image from that guest trial. The
existing platform framebuffer, heap, scratch, and some OS calls still use
absolute addresses that do not necessarily appear in ELF relocation tables.
The port still needs OS-owned stack, framebuffer, heap, and scratch,
long-session handle safety, and a hardware-safe code placement method.

An [image layout audit](../../demo/flowce/evidence/flowevo-pic-image-audit.json)
then extracted the full **1,968,632-byte** binary and checked all 7,760
ARM REL records. It classifies **27 flash-to-flash**, **5,437 RAM-to-flash**,
and **2,296 RAM-to-RAM** references, with no flash-to-RAM references. A
simulated relocation of the 104,000-byte mutable image applied the 7,733
RAM-site records. For this link, `r9` must point to the start of the RAM
image; the linker places the GOT table 59,608 bytes into that image. This
checks the packer's offset and pointer arithmetic offline. It
does not execute that relocated image or prove the OS can grant and retain
the whole block on hardware.

Moving every `.rodata` input section into RAM linked, but raised the
initialized RAM image to 247,812 bytes plus 44,064 bytes of `.bss` and
144 bytes of `.dynamic`. It still left **205** flash-to-RAM relative
relocations, including Newlib's non-PIC references to relocated constants.
The entire read-only-data move is not a useful shortcut
for the measured memory budget. The [alternate link report](../../demo/flowce/evidence/flowevo-pic-rodata-ram.json)
records the counts. The compiler and linker evidence does not
establish that a 1:1 FlowEVO image fits OS-granted RAM or Archive.

## Reproduce

First prepare the pinned sources and a matching Home state/flash using the
[OS allocated stack trial](os-owned-stack-trial.md#reproduce). Keep its
`.build/flowce/giac-guest-<run-id>` directory. Then run from the repository
root:

```powershell
python demo/flowce/probe_pic_compile.py --scope all --jobs 4
python demo/flowce/probe_pic_support.py
python demo/flowce/probe_pic_link.py
python demo/flowce/probe_pic_link.py --nano-libc
python demo/flowce/probe_pic_link.py --rodata-ram
wsl --exec bash demo/flowce/build_pic_newlib_wsl.sh
python demo/flowce/probe_pic_link.py --pic-newlib
python demo/flowce/audit_pic_image.py
```

Then pass the directory printed by the earlier guest probe. For example:

```powershell
$run='.build/flowce/giac-guest-22j7f4kw'
python demo/flowce/validate_pic_ram_relocation.py $run
```

The scripts put object files, the PIE ELF, relocation inventory, GDB
transcript, and JSON reports under ignored `.build/flowce/` paths. The
committed sample and link reports record verified runs. No hardware package
is produced. The later guest trial proved relocated initialized data in one
emulator lifecycle. The next implementation step is to supply owned heap,
framebuffer, stack, and scratch, then test movement and release under
pressure. The rebuilt PIC Newlib link removed the earlier stock Newlib
flash-to-RAM relocation sites; its runtime parity still needs wider testing.
