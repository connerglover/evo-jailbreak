---
title: Statistics list persistence trial
sidebar_position: 43
---

# Statistics list persistence trial

The [statistics screen trial](xip-statistics-trial.md) enters four x/L1 and
four y/L2 values through the original FlowCE data editor. This follow-up
checks that the same data survives normal app Quit, an OS-owned session
write, a fresh Evo emulator boot, scanner reinstall, and opening the
Statistics screen again.

## Reproduce

After building the [OS-owned XIP image](xip-archive-named-trial.md#reproduce),
run the ownership and statistics validators, then the persistence replay:

```powershell
python demo/flowce/validate_pic_owned_data.py .build/flowce/giac-guest-<run-id>
python demo/flowce/validate_xip_stats.py .build/flowce/giac-guest-<run-id>
python demo/flowce/validate_xip_stats_persistence.py .build/flowce/giac-guest-<run-id>
```

Run the persistence validator last if other validators share that directory:
its Quit helper writes `quit-home.flash`. The validator exits the data
screen, takes the upstream Quit path, checks the firmware release trace and
OS handle count, parses the newest CRC-valid default `session.xw` record,
then sends `XIPSCAN.py` through guest USB to reinstall FlowEVO after a fresh
boot. Finally it opens More → Statistics from SmartPad and recomputes the
linear fit from the restored lists.

## Observed result

Quit saved generation **4** of the default Archive session with **98 bytes**
of Giac state. The category 0 OS handle count returned from **695** while
active to **694** after Quit, and the firmware release routine was traced.
After a fresh boot and scanner reinstall, the data editor visibly restored
x/L1 = `1, 2, 3, 4` and y/L2 = `3, 5, 7, 9`:

![FlowEVO statistics lists restored after fresh boot](evidence/flowevo-stats-restored.png)

Selecting **fit → Linear** again produced **y = 2x + 1** and **r² = 1.0**
from those restored lists:

![FlowEVO linear fit recomputed after fresh boot](evidence/flowevo-stats-restored-linear.png)

The [checked record](../../demo/flowce/evidence/flowevo-xip-stats-persistence.json)
contains the session generation, state length, allocator result, and exact
screen hashes. The XIP executable remained byte-for-byte unchanged and all
guest stages reported zero resets.

## Limits

This is emulator-only evidence for two small lists and one normal Quit.
It does not prove all variable types, CE file-format compatibility,
interrupted writes, storage pressure, physical loading-screen persistence,
or safe long sessions on hardware. The visible list values are checked by
the pinned screen fixture; the validator does not decode Giac's internal
serialized variable representation.
