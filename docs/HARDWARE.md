# TI-84 Evo hardware observations

These are owner-reported calculator screens from 2026-12-27, except the Windows
USB enumeration. They are distinct from disposable emulator flash evidence.
The owner clarified that the programs were from a slightly newer MicroCAS
package than the public download at cas.connerglover.com, and those programs
were deleted before this SmartPad test. No full device Archive export was made
available. The public package is not a byte-for-byte backup of this calculator.

| Step | Observation | What it establishes |
| --- | --- | --- |
| USB and OS | Windows reported `USB\\VID_0451&PID_E018`, TI-84 Evo, COM4. The owner read OS `7.1.0.4421`. | The connected device reports the pinned OS version. USB enumeration is saved in ignored `.build/hardware-usb-detection-2026-12-27.json`. |
| Read-only Archive scan | `ArchiveLayout.py` printed `ARCHIVE 42 0 10 16531352`. `ArchiveSpan98304.py` printed the same line. | Ten physical headers were followed; the 98,904-byte candidate footprint read erased. |
| First SmartPad install | `SmartPadCandidate10.py` printed `NATIVE 42` (SHA-256 `6fd42ff1cd68c9c4ba8ec5a48edd96fec1857cd74ab7a403a70bba6a5e893919`). | The guest installer reported two completed Archive writes. |
| Ordinary off/on | No `EVOAPP` tile. `BootState10.py` printed `BOOT 42 591746098 591746098 0 1049600`. | Both Archive headers were present, but the extra launcher pointer was zero and VTOR was stock after this off/on cycle. |
| Read-only scan after off/on | `ARCHIVE 42 0 12 16529216`. | The two records persisted; the next header moved down exactly 2,136 bytes. |
| Guest `Reset RAM` | An `EVOAPP` tile appeared. Opening it looked like SmartPad to the owner. | The unsigned relocated SmartPad launched from the extra tile after a real RAM reset. This is a visual owner report, not a recorded instruction trace. |
| After closing SmartPad | The extra tile disappeared. `BootState10.py` printed `BOOT 42 591746098 591746098 16530008 538181632`. The owner thinks `2nd`+`mode` was used to close it. | Launcher pointer and relocated VTOR remained active, while Home no longer showed the tile. The emulator reproduced tile loss on exit and a stale seventeenth source-slot word was identified. |
| Retirement of first hook | `RetireSmartPad10.py` printed `NATIVE 42` (SHA-256 `0d3452e21bbc2656ec4b83bc66a77abcd9b174864fcb2d59a008929583cdc6e3`). | The exact retirement payload reported success. The later scan found an unexpected retired preexisting record, so the flash state needs more inspection before compaction. |
| Post-retirement read-only scan | After another `Reset RAM`, `ArchiveLayout.py` printed `ARCHIVE 42 5 9 16531896`. | The first retired header encountered is 544 bytes *above* the original free address, so it is a preexisting record rather than either of the two new exploit records. Do not run GarbageCollect until that record is identified and its data preservation is handled. |
| Retired-record status | `RecordStatus10.py` produced `RECORD 42 59176098 0 500`, `NAME 42 464`, and `EXPLOIT 0 0` as transcribed by the owner. | The older record reports status 0 and a 500-byte data length; both exploit status bytes are also zero. The transcribed magic value may have lost a digit, so it is not used as an exact-match assertion. |
| Retired-record prefix | `RecordDetail10.py` produced `D0 0x0 0x440a02`, `D1 0x445a4508 0x1`, `D2 0x1e8 0x18`, and `D3 0x1d0 0x0`. | Its first 32 data bytes do not match the tested archived Python source prefix. The record is not yet identified. |

The initial scan counted ten active records before installation. The later scan
counted nine active records before the older retired header. Thus this header
was not reported retired by the initial scan; exactly when and why its status
changed is still unknown. The owner's earlier deletion of MicroCAS programs
does not by itself explain that change.

The corrected Home hook reopens SmartPad after exit and after `Reset RAM` in
the emulator. `tools/validate_smartpad_reinstall.py` retired both old records,
ran guest GarbageCollect, restored `ARCHIVE 42 0 10 16531352`, installed the
corrected hook, and reopened SmartPad after exit and `Reset RAM` on disposable
flash. Its evidence is in ignored `.build/smartpad-reinstall-9lnbizzd`.
That recovery sequence has not yet been completed on the calculator. The
unexpected retired preexisting record requires a read-only inspection first.
`RecordIdentity10.py` reads the retired header metadata and another 32 data
bytes. The focused synthetic emulator trial left Archive and signed images
unchanged; hardware output has been requested but is not yet available.
