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
| Guest-only GCFIXC data | SHA-256 `0a17645d96d96d994cd82f8cf46cab6288ce89e8ddf3849df26fdb74501bd27f` |
| Two Home selections | `COLTOG` draws cyan; `NEWTEST` draws green; screenshot hashes differ |
| Home artwork | 64×64 cyan/yellow large diamond and green small diamond; selected and idle pixels checked across both icons |
| Home titles | `EvoColor` and `GreenPanel` pointers and title pixels differ by selection |
| GarbageCollect, Reset RAM, cold boot | Both carrier screenshot hashes remain identical across all four phases |
| Apps list | Opens after GarbageCollect and Reset RAM without a new reset |
| Content | Active Archive payload hashes and signed image bytes remain unchanged through GC and reset |

The validator evidence is in ignored
`.build/evop-home18-persistent-z8rdqfcr/summary.json`. A separate focused
emulator check also selected tile 16, moved Up to tile 12, and read a cleared
selection latch (`0x2014050c == 0`).

This is a **two-program dispatch proof**, not separate native App
registrations. The guest hook synthesizes the second icon from the pinned
EvoColor RLE icon, stores it in the adjacent RAM buffer, and uses a separate
provider callback. Its selected and idle colors are distinct from the first
tile's colors. The example art is **fixed in this guest build**: the 12×12
EVIC assets in EVOREG are used by the EVOMENU screen, not yet converted into
64×64 Home assets. A general builder needs a bounded per-carrier Home icon
format and Archive lookup before these visuals can be called configurable.

Both Home descriptors still use launcher index 0. A focus-selected locale
pointer gives the second tile a distinct Home label; the Apps list still has
one `EvoColor` entry and one App-info callback. The Apps list also opened
from the focused second tile without changing its stock screenshot. Adding
another native App identity requires a separately audited launcher slot or a
safe OS registration path. The guest variant is disabled in the physical
builder's default path; no part of this overlay has run on the calculator.
The [index-9 identity probe](EVOP_NATIVE_APP_IDENTITY.md) confirms that a
second descriptor alone does not extend the OS launcher table.

The later [EVIC guest checkpoint](EVOP_HOME18_EVIC_GUEST.md) builds both Home
icons from separately archived selected and idle EVIC/1 assets. The binding
is done while building its disposable boot record.
