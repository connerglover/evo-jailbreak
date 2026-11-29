---
title: Launcher persistence and separate app feasibility
sidebar_position: 26
---

# Launcher persistence on OS 7.1.0.4421

The calculator owner's longer loading-screen boot removed the SmartPad hook
and theme but retained the archived `EV2CODE` and `EV2DATA` modules. The
existing Python loader could reinstall them afterward. This investigation
asks whether the archived code can attach itself at boot, add a separate Home
tile, or arrive as an unsigned firmware app. **None of those three outcomes is
established yet.** The proven path is a manually reinstalled, Archive-backed
SmartPad shell.

## Reproduce the firmware and emulator checks

From the repository root, use the supplied 7.1.0.4421 bundle and the sibling
`ti84evo-emu` checkout. Build its release CLI if needed:

```powershell
cargo build --release -p evo-cli --manifest-path ../ti84evo-emu/Cargo.toml
python tools/audit_launcher_registry.py
python demo/flowce/validate_app_install_boundary.py
```

The audit is read-only. The second command provisions a fresh emulated unit,
uses the Arm GNU debugger to record two guest writes to the SmartPad slot,
copies its emulator flash file twice, changes **one byte in each disposable
copy**, and cold-boots all three. It writes full output, PNGs, and
`summary.json` under an ignored `.build/app-install-boundary-*/` directory.
It never changes the supplied firmware bundle or a calculator.

## What the firmware fixes in place

The bundle SHA-256 is
`86fe1b026bbea4538511f6b3241b19c77361dfb95259d0105c941a2459953a96`.
Its OS image has eight adjacent app-record pointers at `0x00613306`, IDs
`0xb1` through `0xb8`: Conics, EasyData, Inequalz, PolyRoot, SysSolve,
Python, Transfrm, and SmartPad. Each pointer resolves to a record whose ID
and name the audit checks. The guest's launcher table starts at
`0x200a75c0`; its index 0 is empty, and indices 1–8 correspond to those
eight apps in the [observed Home state](../LAUNCHER_HOOK.md). The entry,
exit, and validity routines at `0x0039f546`, `0x003a2ee2`, and
`0x0044b670` each compare the requested index against 8 before using the
table.

The cold-boot guest watchpoint recorded the OS's copy instruction at
`0x0047d112` writing `0x90` to `0x200a75e0`, then `0x43` to
`0x200a75e1`, five cycles later. At the second stop, the debugger showed
`r0=0x00613324` (source after reading the second byte),
`r1=0x200a75e2` (destination after writing it), and `r6=0x43`.
Those bytes come from the SmartPad record pointer at `0x00613322` in the
firmware list. This is direct emulator evidence that boot reconstructs the
SmartPad table slot from firmware, explaining why a RAM-only replacement is
lost on a fresh boot.

This is strong evidence that the **current launcher has eight app positions**.
It does not prove that every Home drawing routine uses the same bound. Simply
putting a ninth record in RAM will not pass the three checked lookup paths.
Replacing a record pointer in one of the eight positions is the route already
exercised by the SmartPad probe; the table is SRAM and its modification is
volatile.

## Cold-boot signature check

The emulator trial produced these results from the same provisioned flash:

| Flash copy | Change | Cold-boot screen | AIRCR resets |
| --- | --- | --- | --- |
| Stock | None | [Home grid](evidence/app-install-stock-home.png) | 0 |
| OS image | Byte at `0x00500000`: `3c` → `3d` | Install OS & Apps | 0 |
| SmartPad image | Byte at `0x00674700`: `10` → `11` | [Install OS & Apps](evidence/app-install-rejected.png) | 0 |

The two changed copies produced identical PNG hashes
(`62572295cdf0660996878874298ba98913c47c6ca2254d76ccf3eb13e160d37f`);
the stock Home PNG hash was
`a9e46fe62a7024878c4efe26ccd08f247e0ab0c06e2983e6d41504fce91b8e44`.
The trial checked zero guest-requested resets. The install screen is a boot
decision, not an app crash. The sibling emulator's
`docs/hardware/boot-flow.md` traces the
secure firmware service that validates the OS image's hash, RSA signature,
security counter, product ID, and required auxiliary image headers. The
one-byte SmartPad result shows that this supplied boot path also refuses a
changed auxiliary app image. The trial does **not** identify exactly which
auxiliary-image check rejected it.

The [custom OS feasibility note](custom-os-feasibility.md) separates direct
emulator image injection from the modeled signed update path and the guest's
own image checks. Loading a supplied image in the emulator is not evidence
that an unsigned update can be installed on hardware.

The OS image also contains the English error text “This application is not
properly signed to run on this calculator” at `0x0056e4fd`; the firmware
audit checks those bytes. That string is a clue that a separate app launch or
installation path reports signature failures. Its presence alone does not
identify the caller or prove which package formats it accepts.

Directly altering an app image therefore does not give an unsigned app on the
current emulator boot path. This is a deliberately altered flash file, not a
guest USB install. It does not rule out an undiscovered guest installer bug,
a different authorized package type, or a deeper verifier exploit. None has
been demonstrated here, and there is no hardware evidence for modifying an
app flash slot.

## Persistence boundary and route forward

### Does the retained full image run by itself?

The [owned callback fiber trial](owned-callback-fiber-trial.md) transferred a
2,023,612-byte `GIACTXT` image through guest USB and opened it once through
the SmartPad hook. To check a fresh boot independently, run:

```powershell
python demo/flowce/validate_archive_boot_execution.py <evidence_dir from the callback fiber trial>
```

The validator copies the installed guest flash, boots it with **no saved RAM
state**, traces the exact image's Archive address range for 700 million guest
cycles, and compares the image bytes before and after. In the recorded run,
the image at `0x00e11f10` had the same SHA-256 before and after boot, no
instruction in that range executed, the stock Home grid appeared, and there
were zero guest resets. The compact [record](../../demo/flowce/evidence/flowevo-archive-boot.json)
contains the size, hash, trace count, and Home screenshot hash. This shows
that **this ordinary archived module did not autoattach during that boot
interval**. It does not rule out another Archive type, a later event, a
firmware startup hook, or an installer vulnerability.

| Component | After long loading-screen boot | Evidence |
| --- | --- | --- |
| SmartPad launcher hook | Gone | Owner's physical observation; emulator [fresh-boot replay](phase-7.md#fresh-boot-emulator-recovery) |
| Archived app carriers | Retained | Owner's Archive check; emulator USB directory check |
| Theme and editor RAM | Cleared | Owner's theme observation; emulator replay |
| Automatic native reinstall | Not observed for this full-image carrier; other paths unknown | Fresh emulator boot retained its bytes but executed no instruction in its range during the checked interval |
| Independent signed Home app | Unknown | Fixed eight-position launcher and changed-image boot rejection constrain the current route |

An Archive-backed SmartPad replacement remains the practical design: retain
the native image and settings in Archive, then reattach the volatile callback
after a loading-screen boot. To make it automatic, a separate, **verified
boot-time execution path** would have to run before or at Home and load the
Archive image. An archived module by itself is data; its survival does not
make it execute during boot. A custom Home shell could offer many app entries
inside SmartPad, but that is a replacement for one built-in tile, not a ninth
firmware app.

The next investigation should trace OS startup and Archive enumeration for
an existing user-controlled autorun hook, then test a harmless marker through
guest delivery and a fresh emulator boot. If no such hook exists, keep
manual reattachment as the supported recovery path. Separately, the full
FlowEVO image still clears RAM on the owner's calculator at its first splash
key despite passing the emulator; resolve that mismatch before proposing a
persistent full-image shell hardware trial.
