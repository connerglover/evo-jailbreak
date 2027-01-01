# Guest-installed authenticated first-Home activation

OS 7.1.0.4421 emulator evidence only. No physical calculator was used.

The activation-bound host plan is `.build/terminal-auth32-activation-plan-gzsemtt2/summary.json`. Its EVJRNL2 digest is `404df78412a659ecb0d6d374b61de956a38afc81b4f3fdeea259b901df558307`; it binds the 32 KiB activation-wrapper GCFIXE and corrected no-retire GCFIXC. This differs from the earlier read-only E journal digest. The guest-installed E and journal setup is `.build/fallback-combined-v2-setup-gawoxjgd/summary.json`.

The full guest trial `.build/fallback-combined-v2-full-hqbhkche` executed C data stages 0–41 and committed slots 0–41. Guest programs then wrote both terminal intent words. Its saved `terminal-word1.flash` is the exact pre-activation source. The old full-trial driver stopped at its assertion that cold boot must leave persistent flash unchanged. That assertion is appropriate for the read-only E wrapper, but the activation wrapper intentionally writes the C header magic at first Home. The trial was **not replayed**, and its manual magic stage was **not run**.

`tools/validate_terminal_auth32_guest_activation.py` pins that saved pre-magic
flash by SHA-256, boots an independent copy, and checks the intended
transition. Its passing rerun is
`.build/terminal-auth32-guest-activation-msrxdkvq/summary.json`:

- First cold Home requested no reset and changed exactly four persistent bytes at C header address `16391656`: `ff ff ff ff` to `32 54 45 23` (`2TE#`). The signed flash region was unchanged.
- The first Home still showed fallback E's 17-tile grid. A second cold boot showed the newly activated C's 18-tile grid. An OS Reset RAM retained the 18-tile Home and cleared the transient activation marker.
- A mutated journal token refused activation with marker `0xb5`; a mutated binding refused with marker `0xb4`. Both left their input persistent flash unchanged and requested no reset.

`tools/validate_terminal_auth32_guest_postflight.py` pins the activated flash
by SHA-256 and checks a separate copy. The passing rerun is
`.build/terminal-auth32-postflight-input-8g8qfot5/fallback-postflight-v2-e0dwzf88/summary.json`.
Before and after GarbageCollect, the emulator retained the corrected C's
18-tile Home, opened the Apps list, and kept the selected and idle custom icons
distinct and stable. GarbageCollect relocated EVJRNL2 byte-identically and
preserved active C and E records and signed flash. The final OS Reset RAM left
the complete persistent flash region unchanged.

This establishes autonomous first-Home activation and subsequent GC durability from guest-installed E, journal, and C in the emulator. The wrapper does not itself install the 43 C stages; those were run by guest Python programs in this trial. Physical hardware validation remains separate.
