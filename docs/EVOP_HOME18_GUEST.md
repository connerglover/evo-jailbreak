# Two Home tiles: guest-only checkpoint

`python tools/validate_evop_home18_persistent_guest.py` builds a source-only
GCFIXC variant and tests it in a copied emulator flash image. It does not
produce a calculator installer. The source fixture is SHA-256 pinned; the
validator overlays only its active GCFIXC data in the disposable copy, then
transfers two independent EVOP/1 carriers and their EVOREG manifest.

The fifth-row Home grid contains two descriptors. Both alias the existing
index-0 App launcher. A guarded SysTick hook captures selection 16 or 17 before
Home clears the grid. The guest runner consumes that selection to load the
corresponding archived carrier. Focus outside those two descriptors clears the
selection latch; the OS's second launch callback is forwarded to the loaded
carrier once.

The full validator passed on OS 7.1.0.4421 in the emulator:

| Check | Result |
| --- | --- |
| Default physical GCFIXC builder data | SHA-256 `bfc9624bc997d9a5e4c32fcc44a8c7ea72968eb91b069c3b40513fd5a0a913ba`, byte-identical to saved fixture |
| Guest-only GCFIXC data | SHA-256 `46359db1ee4d63bf8104b237089cbca61047394fbf66267010f780a83cfd8305` |
| Two Home selections | `COLTOG` draws cyan; `NEWTEST` draws green; screenshot hashes differ |
| GarbageCollect, Reset RAM, cold boot | Both carrier screenshot hashes remain identical across all four phases |
| Apps list | Opens after GarbageCollect and Reset RAM without a new reset |
| Content | Active Archive payload hashes and signed image bytes remain unchanged through GC and reset |

The validator evidence is in ignored
`.build/evop-home18-persistent-r8bw79yj/summary.json`. A separate focused
emulator check also selected tile 16, moved Up to tile 12, and read a cleared
selection latch (`0x2014050c == 0`).

This is a **two-program dispatch proof**, not separate native App
registrations. The two descriptors currently share one icon provider and
EvoColor App information. Distinct Home art, selected/idle art per tile,
separate App metadata and deletion behavior still need a bounded registration
design. The guest variant is disabled in the physical builder's default path;
no part of this overlay has run on the calculator.
