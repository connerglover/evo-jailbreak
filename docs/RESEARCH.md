# Persistence and unsigned-app research

Target firmware: TI-84 Evo OS 7.1.0.4421, bundle SHA-256
`86fe1b026bbea4538511f6b3241b19c77361dfb95259d0105c941a2459953a96`.

## Established boundaries

| Observation | Evidence | Consequence |
| --- | --- | --- |
| The Python exploit runs Thumb code in SRAM. | Emulator instruction trace and owner's reported `NATIVE 42` on hardware. | A native entry point exists, but it starts in nonsecure RAM. |
| A SmartPad callback can be changed in RAM and used after Python exits. | Earlier emulator callback traces and owner reports, retained in the archive tag. | A temporary launcher hook is possible. It is not boot persistence. |
| A long loading-screen boot removed the hook while archived modules survived. | Owner observation; earlier emulator cold-boot replay. | Archived bytes alone do not autoexecute. |
| Boot reconstructs the eight-entry launcher table from firmware. | Earlier emulator write watchpoint at `0x0047d112`; static audit in `tools/audit_launcher_registry.py`. | A RAM-only app record or ninth tile is lost or rejected on fresh boot. |
| Changing one byte of the OS or SmartPad flash image caused the emulator to show “Install OS & Apps” at cold boot. | Earlier disposable-flash experiment, retained in the archive tag. | Directly modifying those images has not yielded a bootable unsigned app. |
| The unsigned-app error belongs to a firmware message table. | Static audit: table slot `0x00518148` points to `VALIDATION\vThis application...` at `0x0056e4f2`. | The text is present, but this does not locate the verifier or its caller. |
| The secure boot validation service returns distinct errors for OS and SmartPad damage. | `tools/trace_boot_validation.py` stopped at BSP `0x00105e4a` after secure service `0x40000107`: stock returned `0`, one-byte OS change `1`, one-byte SmartPad header and payload changes each `4`. | The BSP maps these to events `0`, `0x13`, and `0x11` respectively. |
| Both SmartPad mutations fail the app-image digest comparison. | The verifier reaches `0x100bdcc6` after a 32-byte comparison in `0x100bd6b4`, then sets status `4` at `0x100d8348`. The captured app index is `7` (zero based), the SmartPad image. | The current modified images fail SHA-256 integrity before launch. This does not establish the later signature-check path or a bypass. |

The current focused validators are `tools/validate_exploit.py` and
`tools/validate_boot_boundary.py`, and `tools/trace_boot_validation.py`. They use the sibling `ti84evo-emu` checkout
and leave reports under ignored `.build/` directories.

These are separate barriers. **Surviving a RAM reset** requires a verified
boot-time execution path or an accepted persistent image. **A genuine app like
SmartPad or EasyData** requires an installable app image and working launcher
registration; a Python module or SmartPad replacement does not satisfy that
criterion. The string “This application is not properly signed to run on this
calculator” exists in the OS image, but its caller and package checks still
need to be traced.

## Next experiments

1. Trace the guest app installer and the verifier after a valid digest. Record
   package format, signature decision, and whether a nonsecure caller can
   affect that decision. The status `4` digest failure alone is no bypass.
2. Trace startup and Archive enumeration to find whether any user-controlled
   object is executed before Home after a cold boot. Test a harmless marker
   through guest USB delivery and a fresh emulator boot.
3. If a candidate survives, repeat from a **new RAM state** and check its
   execution trace and Home behavior. Distinguish retained data from execution.
4. Only after emulator validation, test the smallest reversible candidate on
   physical OS 7.1.0.4421. Record reset type and post-reset behavior. Hardware
   execution and signature bypass remain unverified.

The earlier FlowEVO and shell experiments remain available at
`archive/pre-exploit-only-2026-12-26` without occupying the active exploit tree.
