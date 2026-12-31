# GD23 GDNEXT RAM cleanup (armed, unspent)

The interrupted GD23 postflight left one RAM Python variable, `GDNEXT` type 15 size 5,560. The saved passive screenshot reads `GDNEXT 88`. This cleanup only removes that exact RAM variable. It does not resolve the original GD23 stage or create its missing boundary certificate.

[`cleanup_gd23_ambiguous_gdnext_ram.py`](../tools/cleanup_gd23_ambiguous_gdnext_ram.py) is armed for independent review. Its default command reports status without opening a port. The fixed cleanup output and independent one-use intent are both absent. The original GD23 claim, marker, lock, and event log stay in place.

The script pins the original GD23 claim `bf76db4b...`, marker `34b30e42...`, lock `7098ef6f...`, and event log `e3923cbf...`. It also pins the passive screenshot SHA-256 `9e4665af3a2de26bcf2ab9d2b45868e50736f24fdc95f0ae69f3da596a7ccd4f`, the passive identity file, and the full 23-row directory. The directory has exactly 13 Archive variables and `GDNEXT` as its sole RAM Python variable.

A future physical run would fetch fresh device info and the full directory. It must match the reviewed identity and saved directory before creating the durable one-use intent. After the intent is flushed, the only mutation is `--delete-file GDNEXT 15`. The after-directory must equal the prior directory minus that exact row, and the original saved evidence is checked again. Any timeout or mismatch retains the intent and output for manual review. The script never retries a delete.

`python tools/validate_gd23_gdnext_ram_cleanup_fake.py` passed using a disposable fake USB transport and a pinned guest flash copy. It checked the exact command and directory delta, wrong identity and directory refusals before intent, timeout and postcheck intent retention, lost-output replay refusal, source pin refusals, unchanged guest flash, and wrong-token and wrong-port CLI refusals. Evidence: `.build/gd23-gdnext-cleanup-fake-20quh4hq/summary.json`. This is a fake USB control; no calculator cleanup has run.

## Reviewed entry pins

- Cleanup script SHA-256: `e39a0a9d719f9146335e5815924b524284c56ca3309db1c00e02bec47b9019c8`.
- Enabled fake validator SHA-256: `e8f98dfed5d04a703fa6b358fbe3dd8406ad9b1a1466bd4cda6400a85fabb4fb`.
- Exact arm token: `GD23-GDNEXT-RAM-CLEANUP-ONE-USE-bf76db4bb20785b5-9e4665af3a2de26b`.
- One-use output: `.build/usb-control/gd23-gdnext-ram-cleanup-2026-12-30-a`.
- Independent one-use intent: `.build/usb-control/GD23-gdnext-ram-cleanup-one-use-intent.json`.

The exact physical invocation, after a second independent review, is:

```powershell
python tools/cleanup_gd23_ambiguous_gdnext_ram.py --port COM4 --arm-token GD23-GDNEXT-RAM-CLEANUP-ONE-USE-bf76db4bb20785b5-9e4665af3a2de26b
```

No hardware cleanup has run. Do not repeat this command if its result is ambiguous; retain the intent and output for read-only reconciliation.
