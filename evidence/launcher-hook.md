# Launcher hook emulator evidence, OS 7.1.0.4421

Reproduce with `python tools/validate_launcher_hook.py`. This record came from
the supplied 7.1.0.4421 bundle and a fresh provisioned emulator; `HOOK.py` was
sent through guest USB and run from the Python app. The native payload was
40 bytes, SHA-256 `fb0918a69cb16e070cd4f2598c68ef08bcfe5c145479fedddc30a5b886a8278e`.

The Python launcher slot at `0x200a75d8` read through the emulator's GDB stub:

```text
Before HOOK:         0x00647e6c  (Python app record)
After HOOK and exit: 0x00672bf4  (Conics app record)
After fresh boot:    0x00647e6c  (Python app record)
```

Selected nonsecure guest CPU trace after running `HOOK.py`:

```text
1100671383 N 200f3298: ldr r3, [r0, #12]
1100671384 N 200f329a: ldr r3, [r3, #12]
1100671385 N 200f329c: adds r3, #1
1100671386 N 200f329e: bx r3
1100671388 N 200f32d0: ldr r3, [pc, #28]
1100671390 N 200f32d4: ldr.w r1, [r3, #1496]
1100671391 N 200f32d8: cmp r1, r2
1100671395 N 200f32e4: movs r0, #85
1100671396 N 200f32e6: str.w r2, [r3, #1496]
1100671399 N 200f32ee: bx lr
```

The first four instructions are the Python exploit's native trampoline. The
store is the C probe's write to `0x200a75d8` (`r3=0x200a7000`, offset
`0x5d8`). On selecting the Python tile after quitting Python, the emulator
stopped at `breakpoint pc=0x006736d8`, Conics' first callback. The same
breakpoint was **not** reached when selecting Python before running HOOK.

The [run screen](launcher-hook-run.png) shows `NATIVE 42`; the
[home screen](launcher-hook-home.png) shows that the OS returned to its app
grid. These are emulator screenshots. No hardware launcher hook was tested.

## RAM record negative probe

`python tools/validate_ram_record.py` builds a 160-byte Thumb probe into a
separate `RAMHOOK.py`, transfers it through guest USB, and uses the Python app
to place a record and callbacks in its own payload `bytearray`. The probe
returned `NATIVE 42`, and the trace recorded `str r2, [r3]` into the Python
slot. The first `on` key opened **Quit Python App?** with `resets: 0`. Pressing
Enter to confirm produced `resets: 1`; the [screen](launcher-ram-reset.png)
shows the TI startup logo. The SRAM trace contained none of the callback's
`movs r0,#91`, `#92`, or `#93` markers before reset.

At the quit prompt, the slot pointed to `0x200f33f0`. That record still held
`0x200f33d9` at `+16`, and the callback bytes at `0x200f33d0` were
`205b 4770 205c 4770 205d 4770` (the three marker functions). A breakpoint
at secure reset routine `0x100b2628` caught the failure before reset. The
slot still pointed to `0x200f33f0`, but its `+16` word had become
`0x00000003`, and the callback bytes were overwritten. The exception state
showed SecureFault (`xPSR` exception number 7). Its nonsecure stack frame had
`LR=0x003a2efb` (after the OS's `blx r0` at `0x003a2ef8`) and
`PC=0x00000002` (the bad callback target). The buffer was overwritten during
Python exit. A guest-write watchpoint on `0x200f3400` stopped at OS PC
`0x0044a16e` with value `3`. Disassembly shows a word-copy loop, called from
`0x00392a35` during a memory compaction path. The precise allocator policy
remains to be mapped.
