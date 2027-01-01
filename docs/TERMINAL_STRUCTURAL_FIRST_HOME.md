# Read-only terminal first-Home structural probe

`tools/probe_terminal_structural_first_home.py` builds a new disposable OS
7.1.0.4421 layout with `GCFIXE`, `EVJOUR`, and a staged replacement `GCFIXC`.
It compiles a small first-Home verifier into an erased extension of `GCFIXE`
and rebuilds the EVJRNL2 binding around those final E bytes. A 48-byte Home
wrapper calls the verifier from Archive flash. The host then seeds the prior
42 stage targets and all 43 journal tokens, leaving new C magic erased. This
is **host-seeded evidence**, not a guest installer or autonomous recovery.

Run from this repository with the pinned OS bundle and emulator CLI available:

```powershell
python tools/probe_terminal_structural_first_home.py
```

The validated local run saved
`.build/terminal-structural-first-home-zyjo59vw/summary.json`. The valid
host-seeded terminal-intent case returned marker `0xee` on cold Home and after
OS Reset RAM, with zero cold-boot resets and unchanged Archive/signed flash.
Corrupt prefix CRC, an erased prior slot, modified staged C data, and a moved
journal returned `0xda`, `0xdc`, `0xde`, and `0xdf`, respectively. A second
active `EVJOUR` name on a malformed Archive record caused two OS resets before
Home; this is an OS-level negative control, not a verifier result. An occupied
but corrupted slot token still returned `0xee`, demonstrating the unresolved
authentication gap.

For the saved terminal fixture, run the GC control as follows:

```powershell
python tools/probe_terminal_structural_gc_control.py .build/terminal-structural-first-home-zyjo59vw/host-seeded-preterminal.flash
```

The saved GC result at `.build/terminal-structural-gc-dxpegvyq/summary.json`
shows that OS GarbageCollect preserved every active Archive payload and the
signed image. Cold Home after GC reached `EvoProbe` with no guest reset, and
the callback returned `0xd8`: compaction removed the retired old C record and
the incomplete staged C, so this terminal fixture no longer qualifies. This
is a read-only refusal after a real guest OS compaction in the emulator.
This rerun requires the exact `0xd8` marker; the earlier validator accepted
any marker other than `0xee`.

The callback scans at most 64 Archive headers. It requires one active
`EVJOUR`, the selected active `GCFIXE`, a retired old `GCFIXC`, correct journal
format and prefix CRC, 43 occupied slots, the relative E/journal placement,
the complete staged C data and header-tail FNV fingerprints, and erased new C
magic. It writes only a diagnostic RAM marker, then returns to the stock Home
callback. It contains no flash-write call. Archive headers and payloads move
together after compaction, so the scanner does not embed fixed journal or old C
addresses. If compaction discards the incomplete staged C, its fingerprint
check rejects it.

**`0xee` accepts tampered non-erased tokens. It must never authorize the
four-byte magic write.** EVJRNL2 binds the E payload itself, so E
cannot embed the resulting digest or digest-derived expected slot tokens
without a hash cycle. This probe checks that slots are occupied, but it does
not recompute the canonical binding SHA-256 or each slot SHA-256 token. A
non-erased corrupted token can still pass. Consequently `0xee` means only
"structurally plausible".
The test has no hardware claim.
