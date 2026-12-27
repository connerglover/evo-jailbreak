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
| Stock images continue through signature validation. | A stock-boot trace reaches the byte comparison at `0x100bddf4` 18 times, calls `0x100be010` nine times from `0x100bdbc4`, and reaches the post-signature gate at `0x100bde14` nine times. The caller provides a 32-byte digest and a 384-byte signature. | Each of the nine images takes this later authentication path. The modified SmartPad images fail their digest check before reaching it. |
| Rehashing a modified SmartPad image does not make it boot. | `tools/trace_boot_validation.py` changes one payload byte, recomputes the matching SHA-256 TLV over the header, payload and protected TLVs, and leaves the original signature bytes intact. All nine digest comparisons succeed and the signature verifier is called nine times; SmartPad still returns status `4` and is identified as failing app index `7`. | Updating the digest alone cannot authorize an unsigned app. This is an emulator flash-copy trial, not a guest USB install or physical test. |
| Skipping SmartPad's signature TLV does not make it boot. | `tools/trace_boot_validation.py` changes one SmartPad payload byte, recomputes its digest, and changes the signature TLV type from `0x23` to `0x24` in disposable emulator flash. All nine digests compare successfully, but only eight signature verifier calls occur; all nine post-digest gates are visited and secure validation returns status `4` for SmartPad. | The app path rejects this missing recognized signature, even though it does not call the signature verifier for that image. This is not an unsigned-app bypass. |
| One guest-delivered archived Python program persists but does not run during cold boot. | `tools/validate_archive_boot.py` sends `BOOTMARK` to Archive, finds its 56-byte source at flash VMA `0x00ffff99`, then boots without saved RAM for 700 million cycles. A read watch over the full source does not fire, the source remains in flash, and Home reaches the stock screenshot. A separate watch catches nearby Archive metadata read at PC `0x00103afc`. | This object is retained data, not a demonstrated boot-time execution path. The result applies to this object and observed boot, not every Archive record or hardware. |
| The archived native loader can be manually restored and rerun after a fresh boot. | `tools/validate_archived_relaunch.py` sends `deliver/NATIVE.py` to Archive, starts from the flash file without loading sent RAM state, moves `NATIVE` to RAM in Memory Management, and launches it in Python. The new instruction trace reaches `movs r0, #85` at `0x200f32f0`, and the screen shows `NATIVE 42`; no second host transfer occurs. | The exploit is recoverable after a RAM reset without retransmission in the emulator. It still requires user actions and does not autoexecute at boot. Physical hardware has not been checked. |
| A candidate native App variable containing the stock SmartPad image is rejected. | `tools/probe_app_transfer.py` wraps the complete 1,548-byte stock MCUboot image in a CBOR type-11 App envelope, then sends it through guest USB using both `SMARTPAD` and `APPTEST` names. Both transfers finish their data packets and receive `CN`; neither leaves a second image copy. The rejected `APPTEST` flash cold-boots to the stock Home screenshot. A separate directory query listed only user variables, and direct stock SmartPad type-11 export returned `NF`. | This candidate is not an installable App through the ordinary variable transfer path. Stock firmware apps are not exposed through the normal variable directory in this test. |
| The App candidate fails the generic Archive type check before its image is installed. | Breakpoints in `tools/probe_app_transfer.py` stop at `0x003a26dc` with decoded CBOR type `11`, `0x004a6190` with mapped internal type `18`, `0x004a5b00` with Archive eligibility result `0`, and `0x004a6314` with error `0x5b`, which the transfer returns as `CN`. The firmware's mapping table at `0x0044a938` maps external type 11 to internal type 18; `0x003b0794` rejects internal types above 17 for this Archive check. Breakpoints at secure verifier `0x100be010` and Archive constructor `0x00384a5c` are not reached. | Changing only the candidate App image body cannot pass this generic transfer path's first type gate on the tested OS. This establishes no signature bypass and applies to the emulator trial. |
| Passing the first type gate exposes a second explicit App exclusion. | In a disposable emulator session, `EVO_APP_DEBUG_GATE_PATCH` temporarily changes `0x003b0794` to return success after boot and restores the original bytes before saving flash. The `0x004a5b00` breakpoint then sees success (`r0=1`), but `0x004e0796` is reached with internal type `18` and the transfer still returns `CN`. Disassembly at `0x004e06e4` compares the type with `18` and branches to this rejection. The resulting flash matches the unpatched rejected transfer byte for byte. | The ordinary `hh01/xfr/var` route deliberately excludes Apps after its general Archive check. This debugger patch is not guest-reachable and does not install or authenticate an App. App work must find another install path or an actual exploit of these checks. Emulator only. |
| The guest update path accepts the stock OS-and-app package and rejects a rehashed SmartPad mutation. | `tools/probe_update_package.py` sends the 4,147,548-byte stock package through `hh01/upd/pkg?bundle=1&prodnum=23&version=7.1.0.4421`; cold boot reaches Home. With one SmartPad payload byte changed and its SHA-256 TLV recomputed, the same path returns `IN` after all bytes and the end packet, leaves the OS and SmartPad headers erased in disposable flash, and cold boot reaches “Install OS & Apps.” Optional secure breakpoints reached verifier `0x100be010` and failure routine `0x100d8348` during the modified update; the latter held SmartPad record pointer `r4=0x002f4390`. | The update resource is a real package transport, but this modified package is not accepted. Rejection occurs after destructive flash changes in this emulator trial; do not send this candidate to hardware. The secure stops connect the failure to app validation, but do not establish a bypass. |
| An oversized Archive record enables an out-of-record write within Archive in emulation. | `tools/validate_archive_wrap.py` builds native payloads through the existing Python entry. Request length `0xfffffff0` returns success and stores `0xfffffff8` in a record at `0x00ffffd4`. Write offset `0xffff0024` places `EVOR` at `0x00ff0000`; it remains after cold boot. A target at `0x0067f000` is not changed and produces Internal Error 22. Another probe clears an oversized record's live status from `0xff` to zero; cold boot still reaches Home. Neither version appears in the variable directory. | The service's length/offset arithmetic permits this selected Archive write but the tested out-of-Archive target was refused. This persists bytes, not code execution; the malformed record did not supply an autorun path. These probes are emulator-only and should not be sent to hardware. |
| A guest native payload can forge an archived Python record that survives cold boot. | `tools/validate_archive_forge.py` creates a legitimate source record through guest USB, allocates a giant record with stored length `0xffffffff`, then writes an exact copy into the scanner's next 44-byte header slot through the wrapped Archive service. After cold boot, the directory lists `BOOTMARK type=15 archived=true`. A read watch over its unique Python source marker does not fire during 700 million cold-boot cycles, while Home appears. | The Archive scanner accepts a guest-forged persistent record, but this Python source is not executed automatically during the observed boot. No unsigned app installation has been shown. Emulator only. |
| The native entry can write Archive bytes directly through the lower flash writer. | `tools/validate_archive_forge.py` calls `0x001038a8` with a complete, guest-created Archive record and no oversized allocation. The exact bytes appear in erased Archive flash and `BOOTMARK type=15 archived=true` appears after cold boot. A control call targeting erased `0x0067f000` outside Archive leaves the four bytes unchanged and returns failure. | This removes the length-wrap dependency for persistent Archive data, while retaining the tested out-of-Archive boundary. No boot-time code execution or app signature bypass follows from this result. Emulator only. |
| A type-byte change does not turn the archived Python record into a valid App. | On the directly forged record, cold boot reads its eight-byte data prefix through `0x004005ea`, called from the variable constructor at `0x00384abc`; the Python source marker itself is not read. `tools/validate_archive_forge.py` changes prefix byte 5 from `0x11` to `0x0b` in a guest-delivered direct write. The exact record survives a cold boot to Home, but the directory request returns `CN`. | The variable constructor dispatches on a type byte, but changing that byte alone is insufficient to make a usable App record or an autorun trigger. The next candidate needs a valid type-specific body and a demonstrated launch route. Emulator only. |
| A forged Archive record with consistent internal App type still does not install an App. | `tools/validate_archive_forge.py` changes both the record header type and data prefix to `0x12` (the OS's internal App type 18) and writes the exact bytes through the guest native Archive writer. Cold boot reaches the stock Home image. A read watch over its Python body marker does not fire; the user directory omits `BOOTMARK`, and type-11 App export for that name returns `CN`. | The type pair survives as data but does not yield an App tile, boot execution, or a usable App export. Its Python body is not a valid App body. Emulator only. |

The current focused validators are `tools/validate_exploit.py`,
`tools/validate_boot_boundary.py`, `tools/trace_boot_validation.py`, and
`tools/validate_archive_boot.py`, `tools/probe_app_transfer.py`, and
`tools/probe_update_package.py`, `tools/validate_archive_wrap.py`, and
`tools/validate_archive_forge.py`, and `tools/validate_archived_relaunch.py`.
They use the sibling `ti84evo-emu` checkout
and leave reports under ignored `.build/` directories.

These are separate barriers. Manual recovery after a RAM reset is verified in
the emulator; **automatic native execution after reset** still needs a boot-time
execution path or an accepted persistent image. **A genuine app like
SmartPad or EasyData** requires an installable app image and working launcher
registration; a Python module or SmartPad replacement does not satisfy that
criterion. The string “This application is not properly signed to run on this
calculator” exists in the OS image, but its caller and package checks still
need to be traced.

## Next experiments

1. Identify an App installation path outside the ordinary variable transfer,
   or a guest-reachable way to pass both of its App exclusions without
   compromising boot. External type 11 maps to internal type 18 and fails the
   Archive eligibility check; a debugger-only bypass then reaches an explicit
   App exclusion before image validation. The
   OS-and-app package path did not accept a modified SmartPad image. TI's
   [Connect Evo guide](https://education.ti.com/en/product-resources/eguides/eguide-84-evo/evo-connect-user-guide.html)
   describes reinstalling the OS as transferring the OS and apps together.
   Test whether the native exploit can reach persistent state that affects the
   verifier's authentication decision.
2. Continue tracing startup and Archive enumeration. The archived Python marker
   was retained but its source was not read during a fresh boot. The wrapped
   Archive writer can directly forge a directory-visible record. Look for a
   boot-consumed structure that can safely carry a native entry point; the forged Python
   record does not execute automatically.
3. If a candidate survives, repeat from a **new RAM state** and check its
   execution trace and Home behavior. Distinguish retained data from execution.
4. Only after emulator validation, test the smallest reversible candidate on
   physical OS 7.1.0.4421. Record reset type and post-reset behavior. Hardware
   execution and signature bypass remain unverified.

The earlier FlowEVO and shell experiments remain available at
`archive/pre-exploit-only-2026-12-26` without occupying the active exploit tree.
