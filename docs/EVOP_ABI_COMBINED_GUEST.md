# EVOP/1 conformance on the combined guest runner

`tools/validate_evop_abi_combined_guest.py` tests the EVOP/1 container and
callback behavior against a disposable copy of the **guest-installed**
14,080-byte GCFIXC combined hook. It uses the OS 7.1.0.4421 emulator and
guest USB transfers. It does not access a physical calculator or edit the
sibling emulator source.

The validator pins its source flash SHA-256, confirms one active GCFIXC record
and unchanged signed images, then builds a new linked C program. This program
paints green on launch and returns `EVO_PROGRAM_BAD_ARGUMENT` on Up. It checks
that the program launches, that the error returns to Home, and that it opens
again after the OS GarbageCollect command. The GC menu and completion screens
are checked separately; all active Archive payload hashes and signed bytes
must remain unchanged.

Each malformed carrier is transferred to a fresh flash copy. The guest must
return to the same EvoColor fallback screen as a no-carrier control without a
reset or persistent flash write. The cases change the container magic,
version, header size, odd declared code length, oversized declared code
length, CRC, flags, or truncate the code. The host decoder also rejects each
case. An independently linked, runnable **32,768-byte** image must launch; an
image larger than that must be refused by the builder.

The pinned run at
`.build/evop-combined-abi-8pkh0mgz/summary.json` passed. Its independent
program was 104 bytes; all eight malformed carriers produced the same
EvoColor fallback screenshot as the no-carrier control. The 32,768-byte
image launched, and the larger image was rejected at build time. The valid
carrier returned Home after a callback error and relaunched after GC; the
GC menu and completion screenshots matched the OS controls.

Run from the repository root:

```powershell
$env:PYTHONPATH='tools'
python tools/validate_evop_abi_combined_guest.py
```

This is an emulator conformance gate for one OS and one pinned runner build.
It does not establish a stable ABI for future OS versions, all callbacks,
independent Home identities, or calculator hardware.
