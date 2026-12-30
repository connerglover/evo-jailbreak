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
guest Reset RAM test of that transferable package are still required.

## First-Home callback with a guest-archived stage

`tools/validate_v7_rebased_early_hook_reset.py` takes the same 15-record
guest image and **host-patches** its resident hook for an emulator experiment.
It source-builds an 800-byte Archive stage decoder and a 76-byte Home wrapper.
The hook copies them into RAM at boot; the wrapper invokes the decoder once
on first Home. This replaces the hook's prior final-install runner slot in
the disposable image and is not a transferable upgrade.

Archiving `GD00` consumes Archive space. The guest USB transfer created a
2,621-byte active Python record at `0x00fbce7c`, bringing the record count to
16 and the free pointer to `0x00fbce50`. A source-built writer bound below
that record targets `0x00fb9e50`; its complete 12,332-byte target span was
erased before the OS Reset RAM command.

After Reset RAM, the first-Home callback ran without opening Python. The
valid stage returned marker `0x55` and changed 243 persistent bytes, all in
the exact first 256-byte block. Home rendered normally. A separate guest
transfer changed one valid hexadecimal digit in the archived payload. The
decoder returned marker `0x67` and made no persistent flash change. Both
cases preserved signed images and every active Archive record. Evidence:
`.build/v7-rebased-home-reset-0lhh_29m/summary.json`.

This establishes the **stage selection and Reset RAM mechanism** on a
host-patched emulator fixture. A transferable hook containing this decoder,
the rest of the rebased manifest, and a final runner that coexists with the
early callback remain to be built and tested. The older manual stage target
above is valid only when its carrier stays in RAM; an archived carrier must
use the lower target measured here.

The physical calculator has already written `GD00`–`GD10` at the original
target. This rebased layout cannot directly resume or migrate that device;
it is an emulator-only design experiment and does not change the guarded
physical GD11 recovery procedure.
