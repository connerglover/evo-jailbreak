# GD23 owner-assisted readback

The GD23 writer ran once and displayed `NATIVE 42`; its automated postflight
screen capture lost USB before it could certify the result. The writer's
one-use claim and lock remain spent. A prior owner photo of `GDNEXT 88` is
saved under ignored `.build/usb-control/gd23-assisted-status-2026-12-30-a/`
with SHA-256
`0f97a1b34f858735a60f50f3fc8962b82579e096dc81531d3a4a44d57a276782`.

The separately transferred, source-checked read-only `GDBK23` probe was run
by the owner. They reported the exact line `GDBLOCK 44`; no photo was kept.
This line is **owner-reported evidence**, not an OCR-verified screen capture.
The probe has not been retransferred or rerun by the host.

After that report, one USB read-only pass identified the same OS 7.1.0.4421
TI-84 Evo and exported all 13 visible archived variables. Every export matched
the pinned pre-GD23 physical baseline byte for byte. Its ignored evidence is
`.build/usb-control/gd23-post-gdblock44-readonly-2026-12-31-a/summary.json`,
SHA-256
`d60ab41fd6520da67fccf98f9e2e41ed3dd712bfc8606933da483bfc3b4353c9`.
A subsequent read-only directory lists the expected sole RAM Python program
`GDBK23` at 4,404 bytes, plus the same 13 Archive entries. That directory's
SHA-256 is
`9b2c4bf73808c6aba86cfce4dbe842927bde534ccbc95d278176b972d58763bc`.
The USB directory command may change the display; it writes no Archive bytes.

These observations support GD23's expected block state but do not establish
the interrupted automatic postflight chronology or a photo-backed block
result. Keep GD23 **provisional** and do not replay its writer or start GD24.
The disabled, one-use RAM cleanup candidate for `GDBK23` remains off; it
requires separately reviewed evidence and will not write flash.

`python tools/verify_gd23_post_report_saved.py` rechecks the saved GD23
one-use claim, the `GDNEXT 88` photo, the source-matched `GDBK23` export,
the post-report directory, and all 13 raw Archive exports without opening
USB. It returns `POST_REPORT_FILES_MATCH` and explicitly leaves GD23
provisional. A changed-export control was refused. The owner's `GDBLOCK 44`
line is still a conversation report, so this offline check cannot certify
that line or authorize GD24.
