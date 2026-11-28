---
title: Evo OS equation format probe
sidebar_position: 51
---

# Evo OS equation format probe

FlowCE's original File menu can import Y0–Y9 through `get_tivar()`. FlowEVO
currently connects that action to its own `EQY*` Archive records. The Evo OS
graph editor uses a different live variable format. This probe captures that
format from the guest OS before a direct native reader is added.

## Observed guest path

On a freshly provisioned OS 7.1.0.4421 emulator, the
[probe](../../demo/flowce/probe_os_equation.py) opened the native **Y=**
editor, entered `Y1=X²+1`, and used the guest USB service to export Y1. The
[retained resource](../../demo/flowce/evidence/flowevo-os-equation-y1.cbor)
has type 7, name bytes `40 e8 00 00` (`0xe840`, Y1), `arraylen=6`, `size=12`,
and data bytes:

```text
17 e8  2c e4  03 e4  28 e4  02 e4  00 00
  X      ^      2      +      1    terminator
```

The controlled RAM probe found those same token bytes once in the live guest
and found the Y1 name word twenty bytes before them. A read watchpoint during
the USB export stopped at firmware PC `0x0043e39e` as it compared that name.
The USB path called the OS lookup at `0x003bc0a4` with a pointer to the
16-bit Y1 name in `r0`, internal type `9` in `r1`, and zero in `r2`. Its wrapper
at `0x004578e0` returned a handle to the Y1 object. A separate emulator probe
called that wrapper directly from a saved guest state, without USB, and
checked the returned record against the controlled equation. In two
independently staged guest states, the token data appeared at `0x200f4180`
and `0x200f4158`, and the direct lookup succeeded in both. A native FlowEVO
reader therefore needs the lookup rather than either fixed RAM address. The
[machine-readable result](../../demo/flowce/evidence/flowevo-os-equation-probe.json)
records the fresh run's resource hash, addresses, lookup result, screen hash
and zero resets.

For the observed Y1 record, the wrapper returned a handle pointer; one
dereference yielded an object pointer. The name word was at object `+0x18`,
the six-word count at `+0x28`, and the 16-bit token data at `+0x2c`. These
offsets are observations from this OS build and equation type, not an
established public ABI. The direct probe checks them rather than assuming the
record's absolute RAM address.

This probe establishes the format and lookup evidence. The later
[native import trial](xip-os-equation-import-trial.md) uses that lookup to
bring the controlled Y1 into FlowEVO's File menu and evaluate it in the
emulator.
The wrapper's observed arguments and return value are verified in this
emulator state, but record lifetime, token conversion to FlowCE's CE equation
format, deletion and replacement behavior, and physical hardware behavior
remain unproven. The full FlowEVO image still clears RAM after its first key
on the physical calculator.

## Reproduce

From the repository root, with the supplied OS bundle, sibling emulator,
Rust toolchain and Python `cbor2` package:

```powershell
python demo/flowce/probe_os_equation.py
```

The script provisions a fresh guest, creates Y1 using calculator keys, exports
it through guest USB, scans the running guest RAM, and traces the firmware
name read. It then calls the firmware lookup directly and checks its returned
object. It prints the working directory under `.build/flowce/` and writes
the compact checked result and CBOR sample under `demo/flowce/evidence/`.
