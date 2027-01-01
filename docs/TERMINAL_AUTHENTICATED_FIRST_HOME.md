# Authenticated EVJRNL2 first-Home read-only prototype

`tools/probe_terminal_authenticated_first_home.py` builds a disposable OS
7.1.0.4421 Archive layout with a **32 KiB** `GCFIXE`, one `EVJOUR`, and a staged
replacement `GCFIXC`. This differs from the current **12 KiB guest-install
package**. The script seeds the terminal intent with host writes solely in a
new emulator flash copy. No calculator or USB port is used.

The 32 KiB E holds an 8,276-byte canonical EVJRNL2 binding template, 51
immutable Archive guards, SHA-256 constants, a 6,348-byte verifier, and a
48-byte RAM Home wrapper. The compiled verifier reserves 468 stack bytes plus
36 bytes of saved registers; the wrapper saves another 20 bytes while it runs.
The canonical JSON stream is checked byte-for-byte
against `binding()` before the emulator boots. Its one E-dependent field is the
eight ASCII hex digits of the E-data FNV value. At first Home, the verifier
recomputes that value from its own Archive record and substitutes those digits
while streaming SHA-256. This avoids embedding its own resulting digest.
The new E and journal consume 33,920 Archive bytes including headers; the
staged replacement C occupies another 14,124 bytes before activation.

The callback then compares the computed binding digest with `EVJOUR`, checks
the prefix CRC, and recomputes **all 43 SHA-256 slot tokens**, including the
terminal-intent token. It also scans Archive with bounds, checks the unique
active journal and retired old C, verifies the 51 immutable header/span guards,
checks the staged C data SHA-256 and exact header tail, and requires the new C
magic to remain erased. The complete C hash covers all 40 data stages; the
tail and retired status cover the two other prior stages. It writes only a RAM
diagnostic marker and returns to the stock Home callback. **There is no magic
write in this prototype.**

Run in this repository with the pinned OS bundle and emulator CLI available:

```powershell
python tools/probe_terminal_authenticated_first_home.py
```

The script also requires the ignored local source flash pinned by
`build_v7_auto_evop_hook_guest.SOURCE` (SHA-256
`e40fd609ac71a5ec647d2891e7d2032f8036b496cc4908831a14dd6acab8e799`)
and the combined-hook data/header files under `validate_combined_hook_install_guest.HOOK`.
It cannot run from a fresh checkout until those inputs are reproduced. The
guest OS and the sibling emulator source are not modified.

The final local run saved
`.build/terminal-auth-first-home-gu0emmyw/summary.json`. Cold Home returned
`0xef` with zero guest resets, and OS Reset RAM returned to the same Home with
`0xef` again. The emulator reported WFI sleep at the 700-million-cycle cold
run limit. Archive and signed flash were unchanged by these read-only boots.

The successful result is marker `0xef`. A non-erased corrupted slot token must
return `0xb5`; a changed binding digest or E byte must return `0xb4`; changed
staged C data must return `0xb3`. A moved journal must return `0xb2`. A
malformed second active `EVJOUR` name can stop the OS before Home, so that
control is reported separately as a two-reset pre-callback failure. After OS
GarbageCollect removed the retired old C and staged C, active Archive payloads
and signed images remained unchanged, and the callback returned `0xb2` on
cold Home with no guest reset. Compaction does not restore a terminal-intent
fixture.

This checkpoint proves read-only authentication in a **host-seeded emulator
fixture**. It does not show guarded guest installation of the larger E,
automatic activation, calculator hardware behavior, or a one-click installer.
The present 12 KiB guest package cannot be replaced by these bytes in place;
it needs a separate layout and installation plan before integration.
