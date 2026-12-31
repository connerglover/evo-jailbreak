# GD23 assisted GDBK23 handoff candidate

The owner opened the highlighted `GDNEXT` after the automatic readback's
selected-screen failure and reported `GDNEXT 88`. The saved owner screenshot
has SHA-256 `0f97a1b34f858735a60f50f3fc8962b82579e096dc81531d3a4a44d57a276782`
and decodes to 88. The passive device-info and directory SHA-256 values are
`1f788b0fd48e93a2a5e2b456415632a11119321bbec70fdc73530b037926515c`
and `5686156ecbf9177818dcf73e3baf8b3fad13972ba05bb86ad5397bae1683a684`.
Those files are pinned before a new lock can be created. The owner photo is
not a GDBK23 target readback. The original GD23 writer and failed
automatic reconciliation claims and locks remain spent.

`tools/run_gd23_assisted_gdbk_transfer_candidate.py` is a **disabled**
one-use host entry. Its default command reports status without opening a
port. A later reviewed physical arm must pin adapter and fake-validator
sources and the exact current directory.
The candidate uses no screenshot API and sends no calculator key presses.

The bounded physical sequence, if independently armed, is:

1. Check fresh device identity and a directory with the exact `GDNEXT`
   type 15, 5,560-byte RAM row, 13 reviewed Archive variables, and no other
   Python RAM script. Export/hash all 13 against the saved physical baseline.
2. Persist a separate one-use lock and claim. Delete only `GDNEXT` type 15
   from RAM. Require the next directory to differ by that single row.
3. Transfer only the source-built `GDBK23.py` to RAM. Its SHA-256 is
   `de13d7c13e13b9f6c3cae13f6f2b161ff506d3443802f2f060f112a62ce9df12`.
   Require the next directory to add only `GDBK23` type 15, 4,403-byte RAM.
   Recheck identity and all 13 Archive exports.
4. Stop at `AWAITING_OWNER_Y_EQUALS`. The owner manually selects and runs
   `GDBK23` once with `Y=`, photographs the complete result, and stops.
   No host key or screenshot command runs in the transfer entry.

Any wrong identity, directory, export, transfer timeout, or other mismatch
leaves the separate lock and claim for inspection. There is no automatic
replay. No GD23 writer, Reset RAM, or GarbageCollect belongs in this path.
After the owner reports the block result, a separate read-only check must
again verify all 13 Archive exports and an exact-name RAM cleanup of
`GDBK23` before any next-stage decision. The desired result is `GDBK23 44`;
anything else keeps GD23 unresolved. A photo and manual report remain
provisional until their capture order and identity are reviewed.

Run `python tools/validate_gd23_assisted_gdbk_transfer_fake.py` for the
disposable fake transport controls. They do not use COM4 or the calculator.
The suite passed at `.build/gd23-assisted-transfer-fake-5orm4aib/summary.json`:
one exact RAM deletion and one transfer, 13 exports before and after,
no screenshot/key/writer call, and retained claims on failures and replay.
After adding the owner-photo and passive-directory pins, the same controls
passed at `.build/gd23-assisted-transfer-fake-6daa1qo_/summary.json`.
