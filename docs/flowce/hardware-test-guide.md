---
title: Calculator test guide
sidebar_position: 11
---

# Phase 0–7 calculator test record

This page preserves the earlier small-image test procedure and its reported
results. **Do not use it as the next full-image test.** The later FlowEVO
image reached its splash on OS 7.1.0.4421 but repeatedly caused **RAM
Cleared** after the first key, including the KEYRUN early-return checkpoint.
The [no-key checkpoint](hardware-no-key-checkpoint.md) is the next prepared
fault-isolation test; it has passed only in the emulator and needs a separate
deliberate hardware check. The [emulator/calculator correspondence](emulator-correspondence.md)
records which later results are physical and which are emulator-only.

The owner [reported tests 00, 02, 04, 05, 06, and 07 passing, along with
repeat install/removal and a short off/on retaining NIGHT](hardware-results-2026-11-26.md)
on 2026-11-26. The owner then reported that a longer loading-screen boot
cleared the hijack and theme. Those tests do not need repeating unless a
regression appears. Both `EV2CODE` and `EV2DATA` remained listed in Archive
after that boot. Reinstall from those retained modules then showed
`NATIVE 42`, PAPER/empty editor, `NATIVE 95`, and usual SmartPad.
The separate [32 KiB OS memory probe](hardware-owned-arena-probe.md) also
passed. The owner reported its expected `NATIVE 42`, usual
SmartPad, `NATIVE 91`, usual SmartPad sequence on 2026-11-27.
The later [330,980-byte bounded probe](hardware-owned-arena-331k-probe.md)
also passed with the expected `42`, usual SmartPad, `91`, usual SmartPad
sequence. A separate [angle mode probe](hardware-angle-mode-probe.md) is
ready for RADIAN, DEGREE, and GRADIAN; its physical result is pending.
Those hardware reports used the earlier **FLOWCE EVO** title. Current
rebuilds show **FLOWEVO**; the renamed Phase 5 and 6 images have been
revalidated in the emulator, not rerun on hardware.

These archived steps target a **TI-84 Evo running OS 7.1.0.4421**. They check
native SmartPad execution in the earlier images, which do not contain the
full FlowCE CAS. The five positive tests, invalid-image check, and short
power-cycle check have already been reported; their outcomes are linked
above.

## Prepare the files on your computer

From the repository root, run:

```powershell
python demo/flowce/prepare_hardware_kit.py
```

This creates `.build/flowce/hardware-kit/` with one numbered folder per test,
a copied version of this guide, and `MANIFEST.json` with SHA-256 hashes. Use
TI Connect Evo to send the files named in each step. Send `.8mp2` files as
modules and `.py` files as Python programs, as with your earlier SmartPad
tests. The kit was built for OS **7.1.0.4421**; stop if About shows a
different version.

Before starting, open SmartPad and confirm it is the **usual SmartPad**.
If it still shows NATIVE APPS, FLOWEVO, or another hijacked screen, use
the **same installer that created that hook** to remove it first (normally
`NATIVE 95`). Confirm usual SmartPad afterward. If you cannot identify the
active installer, stop and tell me what SmartPad shows.
If old `EV2DATA`, `EV2CODE`, or `EV2LOAD` files remain from an earlier test,
remove them only after usual SmartPad is confirmed.

**For tests 02, 04, 05, and 06:** all three files have the same calculator
names: `EV2DATA`, `EV2CODE`, and `EV2LOAD`. After each successful test,
leave SmartPad with **Y= / Quit**, run that test's `EV2LOAD` again for
`NATIVE 95`, and verify usual SmartPad. Only then remove the old `EV2DATA`,
`EV2CODE`, and `EV2LOAD` in TI Connect Evo and send the next folder's three
files. Never replace or delete an archive code module while its SmartPad
hook is active. If an install shows `NATIVE 0` or anything unexpected, do
not enter the next test; record the display and tell me.
If a test freezes or restarts the calculator unexpectedly, stop the
sequence and report which folder and key produced it.

## Tests in order

### 00 — Graph baseline

1. From `00-graph`, ensure `EVAPP1.8mp2` through `EVAPP4.8mp2` are present
   (send any missing ones), then send `FLOWDEMO.py`. Run **FLOWDEMO** in
   Python: expect **`NATIVE 42`**.
2. Quit Python and open SmartPad: expect **FLOWCE GRAPH** and a parabola.
   Press Up and Down: the curve label should cycle through `X2`, `X3`, and
   `ABS X`. Press Enter: the trace cursor and X/Y readout should change.
3. Leave with **Y= / Quit**. Run **FLOWDEMO** again: expect **`NATIVE 95`**.
   Open SmartPad once more: expect its usual screen.

The four `EVAPP` modules are part of this older demo's installer. You may
leave them in Archive for now; they do not replace the later `EV2` modules.

### 02 — Native loader and cleanup

1. From `02-runtime`, send `EV2DATA.8mp2`, `EV2CODE.8mp2`, and
   `EV2LOAD.py`. Run **EV2LOAD**: expect **`NATIVE 42`**.
2. Quit Python, open SmartPad, and leave it normally with **Y= / Quit**.
   This small runtime sample has no separate visible app screen.
3. Run **EV2LOAD** again: expect **`NATIVE 95`**. Open SmartPad: expect its
   usual screen.

### 04 — Display, font, and keys

After removing the 02 files as described above, send the three files from
`04-services` and run **EV2LOAD**: expect **`NATIVE 42`**. In SmartPad,
expect **EVO SERVICES** and **FLOWCE PAPER**. Check the small **π** glyph.
Press Down, Up, and Enter; the selected item, last key, or count should
change. Leave with **Y= / Quit**, run **EV2LOAD** for **`NATIVE 95`**, and
confirm usual SmartPad.

### 05 — Expression editing and RAM history

Replace the 04 files with the three files from `05-workflow`. Run
**EV2LOAD** for **`NATIVE 42`**, then open SmartPad. Expect **FLOWEVO**.

1. Type `X^2-1` using `X,T,θ,n`, `x²`, minus, and `1`. It should appear in
   the expression box. Press Left then DEL; expect `X^21`. Press CLEAR to
   empty the box.
2. Type `X^2-1` again and press Enter. Expect it under **RECENT** and
   **GIAC NOT LINKED** at the bottom. There should be **no CAS answer**.
   Press Up to recall the expression.
3. Press ON once and note whether **ON CANCEL** appears or the calculator
   instead powers off or leaves the screen. If it powers off, turn it on and
   record what SmartPad shows before continuing.
4. If the native screen is still active, leave with **Y= / Quit** and run
   **EV2LOAD** for **`NATIVE 95`**. Confirm usual SmartPad.

### 06 — Nine FlowCE themes

Replace the 05 files with the three files from `06-themes`. Run **EV2LOAD**
for **`NATIVE 42`** and open SmartPad. Expect **FLOWEVO** with **PAPER**
at the top. Type `X^2-1` and leave it in the editor. Press MODE nine times;
the top-right name should go through:

```text
NIGHT → SAND → MINT → ARCTIC → EMBER → ROSE → GRAPE → FOREST → PAPER
```

The expression should stay visible while colors change. Press Enter; expect
the expression under **RECENT** and **GIAC NOT LINKED**, still without a CAS
answer. Leave with **Y= / Quit**, run **EV2LOAD** for **`NATIVE 95`**, and
confirm usual SmartPad.

## Extra checks when convenient

**07 — Rejected image.** After the last active `EV2` hook has been removed,
its files deleted, and SmartPad is normal, send the three files from
`07-invalid-image`. Run **EV2LOAD** once.
Expect **`NATIVE 0`**, and SmartPad should remain usual. Do not keep this
deliberately damaged `EV2DATA` for later tests; remove all three 07 files
before sending another set. If it unexpectedly displays `NATIVE 42`, run
the same **EV2LOAD** once more for `NATIVE 95`, then stop and report it.

**Repeat install/removal.** With the 06 files installed on the calculator,
run its **EV2LOAD** for `NATIVE 42`, enter and leave SmartPad, then run it
for `NATIVE 95`. Repeat once. Usual SmartPad should work after both cycles.

**Short off/on.** Install 06 again, choose NIGHT, turn the calculator off
briefly and back on, then open SmartPad. Record whether it still shows the
theme screen and which theme, or usual SmartPad. If the theme screen remains,
leave it and run **EV2LOAD** for `NATIVE 95`. If SmartPad is usual instead,
record that result and stop the power test before deleting the modules.

**Long off/loading-screen boot.** The owner reported that a full power-off
ending in a loading screen removed the SmartPad hijack and NIGHT theme.
The owner confirmed that `EV2CODE` and `EV2DATA` remained listed in Archive.
Their presence does not prove that the editable expression or theme was
saved. The callback needs reinstalling after this boot. The owner reported
the Phase 6 reinstall and cleanup passing with the retained modules.

There was **no physical Phase 1 package**: its flash address was found by a
host emulator search. Tests 04–06 are earlier small images; do not expect
exact answers, worked steps, graphs from user expressions, or saved sessions
from those packages. Later full-image trials are recorded separately and
have not passed the first-key hardware gate.

## Send back one compact result

For each test, send the result like `00 pass`, `02 pass`, `04 pass`,
`05 pass`, `06 pass`, or the first step that differed. Also tell me:

- The exact `NATIVE` number on every install and removal.
- Whether usual SmartPad returned after each removal.
- What ON did in test 05 and what happened after any short or long off/on.
- A photo of a screen that looks wrong, if one appears.

These results will be recorded as **physical hardware evidence**, separately
from the existing emulator checks.
