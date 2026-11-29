---
title: Downloaded script through the callback build
sidebar_position: 30
---

# Downloaded script through the callback build

The standard FlowCE v2.4 steps release keeps **File → Run script**. The
earlier [direct-keypad trial](xip-archive-script-trial.md) exercised that
path in the Evo emulator. This trial checks the same original File menu in
the **owned callback-fiber image** that is packaged for later calculator
testing. It is an emulator result on OS 7.1.0.4421, not a physical result.

## Reproduce

Build and validate a full callback-fiber image as described in the
[owned callback trial](owned-callback-fiber-trial.md), then run from the
repository root:

```powershell
python demo/flowce/validate_callback_archive_script.py <evidence_dir>
python demo/flowce/package_callback_trial.py <evidence_dir>
```

The validator writes the text `2+3`, packs it as a CRC-checked Archive
carrier named `SAMPLE.py`, and sends the carrier through the guest USB
receiver. It sends `XIPSCAN.py` separately, starts a fresh guest, installs
the callback hook, opens SmartPad, leaves the splash, chooses **More → File →
Run script**, and selects the downloaded file. The script carrier is data:
FlowEVO reads its text and passes it to native Giac; the calculator does not
import the carrier as a Python program. The reusable carrier format and
ID range are documented in the [direct-keypad trial](xip-archive-script-trial.md).

## Checked result

The guest Archive parser found `SAMPLE.py`, ID 900, generation 1, exact
text `2+3`, and a valid CRC. The original File browser listed it:

![FlowEVO callback File browser showing SAMPLE.py](evidence/flowevo-callback-script-browser.png)

Selecting it caused one File browser list call and two native file reads.
The emulator traced the Thumb entry of FlowCE's original `do_run(const char*)`
at `0x00e4d8e8` in this build. FlowEVO's history and screen showed `5`:

![FlowEVO callback result showing 5](evidence/flowevo-callback-script-result.png)

The image bytes in Archive remained unchanged. Quit returned through the
normal callback path, released the OS allocation, and restored the original
SmartPad slot. The downloaded script remained byte-for-byte intact, and a
valid session record containing `5` remained in Archive. All guest stages
reported zero resets. The [compact result](../../demo/flowce/evidence/flowevo-callback-script.json)
and [native instruction trace](../../demo/flowce/evidence/flowevo-callback-script-native-trace.log)
are committed; full flash, states, and logs remain in the ignored build
directory.

The last-file ID counter read `0` after evaluation because FlowEVO saved a
session after reading the downloaded script. The validator therefore checks
the script's retained Archive record, the read-count change, the result,
and the native `do_run` trace rather than treating that final counter as the
script ID.

## Limits

The full callback image and downloaded script path have not run on the
owner's calculator. A later [25-command callback corpus](callback-math-script-corpus.md)
covers more single-expression CAS syntax through this same File route.
The [multiline callback trial](callback-multiline-script-trial.md) covers LF,
CRLF, one malformed script, and recovery. USB transfer under physical storage
pressure, longer scripts, other errors, and interruption remain open. This
file transport is a FlowCE script feature,
not a general C/ASM application loader.
