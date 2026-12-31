# GD23 user-assisted read-only check

The automatic reconciliation stopped during the first `GDNEXT` transfer,
before a probe ran. Its separate claim and lock are spent and must remain in
place. The original GD23 writer claim, lock, and incomplete boundary also
remain untouched. This path uses no writer and no COM4 automation.

The pinned read-only programs are:

| Program | Path | SHA-256 | Required screen |
| --- | --- | --- | --- |
| `GDNEXT.py` | `.build/resident-distinct-postgc-candidate-v7/GDNEXT.py` | `ff9411e85be32e8c2d5734bcaa563d704c6cd9a1f3fad5342569a74be4b20126` | `GDNEXT 88` |
| `GDBK23.py` | `.build/v7-next-block-probe-23-offline/GDBK23.py` | `de13d7c13e13b9f6c3cae13f6f2b161ff506d3443802f2f060f112a62ce9df12` | `GDBK23 44` |

Wait for the owner's current-screen report. Before either transfer, save a
fresh device-info and directory listing. Use
`python tools/verify_gd23_assisted_readback.py --classify-directory PATH`
on that listing. If it reports `NEEDS_EXACT_GDNEXT_RAM_CLEANUP`, delete only
`GDNEXT` type 15 in RAM with WebTILP, save a new directory listing, and run
`--verify-cleanup BEFORE AFTER`. The verifier requires that the only row
removed is that exact RAM script. Any other RAM Python program or Archive
directory change stops this path. A previous exact-name cleanup receipt is
already pinned, but it does not prove the state after the failed transfer.

Once the directory reports `READY_FOR_READONLY_PROBES`, collect fresh raw
exports of all 13 visible Archive variables and device info. Transfer and
run `GDNEXT.py`, save a calculator screenshot of its result, then remove only
that temporary RAM script. With Python RAM empty, transfer and run
`GDBK23.py`, save its result screenshot, and remove that temporary RAM
script. Collect the 13 raw exports, device info, and directory again. Do
not use Reset RAM, GarbageCollect, a GD23 writer, or the spent automatic
reconciliation entry during this sequence.

The offline verifier accepts one folder containing exactly:

```text
device-info-before.txt       directory-before.txt
device-info-after.txt        directory-after.txt
status.png                   block.png
exports-before/NAME.bin      exports-after/NAME.bin
```

Each exports folder needs one raw `.bin` for each of `APPIMG`, `EVCAPP`,
`ICOAPP`, `EzDcSave`, `TI_DRAW`, `TI_IMAGE`, and `Image1` through `Image7`.
Run `python tools/verify_gd23_assisted_readback.py --verify-evidence FOLDER`.
It checks both source-built program hashes, screenshot OCR for `88` and `44`,
identity, clean Python RAM directories, and all 13 raw export hashes against
the saved physical baseline. Its result is
`USER_ASSISTED_EVIDENCE_MATCHES`, with physical completion still requiring
review of when and how the files were captured. It does not create a GD23
boundary or authorize GD24.

The synthetic and refusal suite passed at
`.build/gd23-assisted-guest-t8051asq/summary.json`. It used copied guest
screenshots and saved export fixtures, tested the exact GDNEXT RAM-row
cleanup delta, and rejected wrong status, wrong block, changed export,
leftover RAM script, malformed cleanup, and a COM4 argument. This is not
evidence that the new physical readback has occurred.
