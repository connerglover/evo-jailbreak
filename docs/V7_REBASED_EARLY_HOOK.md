# Rebased first data stage after an early resident hook

The current v7 `GD00` targets `0x00fbd8e8`. A guest-installed 12 KiB
`GCFIXD` record occupies that address, so the original writer refuses.
`tools/validate_v7_rebased_early_hook_gd00.py` tests a separate candidate
layout on disposable emulator flash. The guest source has 15 Archive records
and one active 12 KiB `GCFIXD` record. Its free pointer is `0x00fbd8bc`; the
next 12 KiB data record could begin at `0x00fba8bc`. The complete 12,332-byte
data and header span there is erased.

The validator source-builds a new 256-byte `GD00` writer for that lower
address. Its guards fingerprint three existing App headers, the full active
resident record, and the **entire** erased target span. The program is sent
as a guest RAM Python variable and manually run:

| Guest case | Result | Persistent flash change |
| --- | --- | --- |
| Entire new target erased | `NATIVE 42` | 243 bytes, all in the first 256-byte block |
| First target byte occupied | `NATIVE 46` | None |

The positive block matches the source v7 data hash. Both cases had zero
resets, kept the 15-record Archive chain, all active record bytes, and signed
images unchanged. The later 12,076 target bytes remained erased. Evidence:
`.build/v7-rebased-gd00-o3h0tbz6/summary.json`.

This proves a **noncolliding manual first writer**, not boot-time invocation
or a complete regenerated manifest. The installed `GCFIXD` callback does not
select `GD00` on Reset RAM. A transferable early callback, remaining data
writers, header activation, retirement, interruption controls, and a full
guest Reset RAM test are still required.

The physical calculator has already written `GD00`–`GD10` at the original
target. This rebased layout cannot directly resume or migrate that device;
it is an emulator-only design experiment and does not change the guarded
physical GD11 recovery procedure.
