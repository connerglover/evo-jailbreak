# GD23 postwrite block receipt candidate

`tools/run_gd23_postreadback_candidate.py` is a disabled, guest-only readback
candidate. It has no physical port option or writer. It checks the saved GD23
guest writer certificate (`0ce925bcc70d06945ae8ad93a6c0e41bbde0643066a6556d38ab429484bc95f3`)
against the reviewed physical GD22 parent (`9229d5452033e0a469761177b98800d11fa9ecfc6db9145f49485ab9ec172ee6`)
and source-built GD23 package block. The saved guest postwrite flash is pinned
to SHA-256 `f4204269dd8816111f0b9864333404959eee4fcd03d08998e551669895c36f3e`.

The separate read-only sequence expects `GDNEXT 88`, then `GDBK23 44`. The
GDBK23 probe is rebuilt from source; its SHA-256 is
`de13d7c13e13b9f6c3cae13f6f2b161ff506d3443802f2f060f112a62ce9df12`.
The guest candidate makes a durable sibling lock and claim before its first
probe. Timeout, wrong status, wrong block, and changed exports retain that
claim and refuse replay. The successful receipt checks screenshot and event
chronology and leaves persistent flash unchanged.

The 13 exports and device identity in this guest are modeled from the saved
physical baseline. The guest image's user Archive bytes are the guest fixture,
not a fresh physical export. A later physical adapter must require an audited
physical GD23 boundary and fresh live identity, RAM, and 13-export checks.
This guest result does not establish hardware GD23 completion or raw Archive
header equivalence.

Run the disposable controls with
`python tools/validate_gd23_postreadback_candidate_guest.py`. The default
candidate command reports disabled status without opening a port.
The positive and refusal suite passed in
`.build/gd23-postreadback-guest-ztyqc3kl/summary.json` with `GDNEXT 88`,
`GDBK23 44`, unchanged persistent flash, retained claims, replay refusal,
and a refused `--port COM4` argument.
