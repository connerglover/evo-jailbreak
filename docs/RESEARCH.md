# Persistence and unsigned-app research

Target firmware: TI-84 Evo OS 7.1.0.4421, bundle SHA-256
`86fe1b026bbea4538511f6b3241b19c77361dfb95259d0105c941a2459953a96`.

## Current GC/Home refresh finding

The owner reported that GCFIXA completed one hardware GarbageCollect but the
Apps list then cleared RAM. Both extra Apps later disappeared after the
read-only ArchiveLayout run and `2nd` + `mode` exit. The emulator reproduced
the latter symptom on the physical-order GCFIXA fixture: Home dropped to 15
entries and the copied SmartPad RAM image was cleared. A guarded GCFIXB
replacement restores the 17-entry Home table and SmartPad image. Seven-stage
guest installation, the same Python exit before and after GarbageCollect,
both Apps, the Apps list, and six refusal controls passed in the emulator.
Hardware GCFIXB is untested. See `docs/GCFIX14.md` for exact evidence.

## Established boundaries

| Observation | Evidence | Consequence |
| --- | --- | --- |
| The Python exploit runs Thumb code in SRAM. | Emulator instruction trace and owner's reported `NATIVE 42` on hardware. | A native entry point exists, but it starts in nonsecure RAM. |
| A SmartPad callback can be changed in RAM and used after Python exits. | Earlier emulator callback traces and owner reports, retained in the archive tag. | A temporary launcher hook is possible. It is not boot persistence. |
| A long loading-screen boot removed the hook while archived modules survived. | Owner observation; earlier emulator cold-boot replay. | Archived bytes alone do not autoexecute. |
| Boot reconstructs eight active App entries from firmware. | Earlier emulator write watchpoint at `0x0047d112`; static audit in `tools/audit_launcher_registry.py`. The live table has an empty index 0 and stock App records at indices 1 through 8. | A RAM-only replacement is cleared at fresh boot unless the Archive entry restores it. This table alone has not supplied a ninth Home App tile. |
| Changing one byte of the OS or SmartPad flash image caused the emulator to show “Install OS & Apps” at cold boot. | Earlier disposable-flash experiment, retained in the archive tag. | Directly modifying those images has not yielded a bootable unsigned app. |
| The unsigned-app error belongs to a firmware message table. | Static audit: table slot `0x00518148` points to `VALIDATION\vThis application...` at `0x0056e4f2`. | The text is present, but this does not locate the verifier or its caller. |
| The secure boot validation service returns distinct errors for OS and SmartPad damage. | `tools/trace_boot_validation.py` stopped at BSP `0x00105e4a` after secure service `0x40000107`: stock returned `0`, one-byte OS change `1`, one-byte SmartPad header and payload changes each `4`. | The BSP maps these to events `0`, `0x13`, and `0x11` respectively. |
| Both SmartPad mutations fail the app-image digest comparison. | The verifier reaches `0x100bdcc6` after a 32-byte comparison in `0x100bd6b4`, then sets status `4` at `0x100d8348`. The captured app index is `7` (zero based), the SmartPad image. | The current modified images fail SHA-256 integrity before launch. This does not establish the later signature-check path or a bypass. |
| Stock images continue through signature validation. | A stock-boot trace reaches the byte comparison at `0x100bddf4` 18 times, calls `0x100be010` nine times from `0x100bdbc4`, and reaches the post-signature gate at `0x100bde14` nine times. The caller provides a 32-byte digest and a 384-byte signature. | Each of the nine images takes this later authentication path. The modified SmartPad images fail their digest check before reaching it. |
| The secure App-image parser enforces the signature TLV shape before verification. | Reading the secure code at `0x100bdb00..0x100bdeff` from a saved emulator Home state shows a type `0x23` check at `0x100bdb74`, a length comparison with 384 at `0x100bdb8e`, and the verifier call at `0x100bdbc4`. The call result is stored on the secure stack at `0x100bdbc8`. The earlier rehashed SmartPad trace reaches this call and still returns App validation status 4. | The existing Archive hook runs later in nonsecure OS startup; its Home callback does not authorize a modified MCUboot App image during this secure validation. A genuine unsigned App image needs a separately demonstrated authorization or validation route. Static disassembly alone does not prove that no such route exists. Emulator only. |
| Rehashing a modified SmartPad image does not make it boot. | `tools/trace_boot_validation.py` changes one payload byte, recomputes the matching SHA-256 TLV over the header, payload and protected TLVs, and leaves the original signature bytes intact. All nine digest comparisons succeed and the signature verifier is called nine times; SmartPad still returns status `4` and is identified as failing app index `7`. | Updating the digest alone cannot authorize an unsigned app. This is an emulator flash-copy trial, not a guest USB install or physical test. |
| Skipping SmartPad's signature TLV does not make it boot. | `tools/trace_boot_validation.py` changes one SmartPad payload byte, recomputes its digest, and changes the signature TLV type from `0x23` to `0x24` in disposable emulator flash. All nine digests compare successfully, but only eight signature verifier calls occur; all nine post-digest gates are visited and secure validation returns status `4` for SmartPad. | The app path rejects this missing recognized signature, even though it does not call the signature verifier for that image. This is not an unsigned-app bypass. |
| One guest-delivered archived Python program persists but does not run during cold boot. | `tools/validate_archive_boot.py` sends `BOOTMARK` to Archive, finds its 56-byte source at flash VMA `0x00ffff99`, then boots without saved RAM for 700 million cycles. A read watch over the full source does not fire, the source remains in flash, and Home reaches the stock screenshot. A separate watch catches nearby Archive metadata read at PC `0x00103afc`. | This object is retained data, not a demonstrated boot-time execution path. The result applies to this object and observed boot, not every Archive record or hardware. |
| The archived native loader can be manually restored and rerun after a fresh boot. | `tools/validate_archived_relaunch.py` sends `deliver/NATIVE.py` to Archive, starts from the flash file without loading sent RAM state, moves `NATIVE` to RAM in Memory Management, and launches it in Python. The new instruction trace reaches `movs r0, #85` at `0x200f32f0`, and the screen shows `NATIVE 42`; no second host transfer occurs. | The exploit is recoverable after a RAM reset without retransmission in the emulator. It still requires user actions and does not autoexecute at boot. Physical hardware has not been checked. |
| A candidate native App variable containing the stock SmartPad image is rejected. | `tools/probe_app_transfer.py` wraps the complete 1,548-byte stock MCUboot image in a CBOR type-11 App envelope, then sends it through guest USB using both `SMARTPAD` and `APPTEST` names. Both transfers finish their data packets and receive `CN`; neither leaves a second image copy. The rejected `APPTEST` flash cold-boots to the stock Home screenshot. A separate directory query listed only user variables, and direct stock SmartPad type-11 export returned `NF`. | This candidate is not an installable App through the ordinary variable transfer path. Stock firmware apps are not exposed through the normal variable directory in this test. |
| The App candidate fails the generic Archive type check before its image is installed. | Breakpoints in `tools/probe_app_transfer.py` stop at `0x003a26dc` with decoded CBOR type `11`, `0x004a6190` with mapped internal type `18`, `0x004a5b00` with Archive eligibility result `0`, and `0x004a6314` with error `0x5b`, which the transfer returns as `CN`. The firmware's mapping table at `0x0044a938` maps external type 11 to internal type 18; `0x003b0794` rejects internal types above 17 for this Archive check. Breakpoints at secure verifier `0x100be010` and Archive constructor `0x00384a5c` are not reached. | Changing only the candidate App image body cannot pass this generic transfer path's first type gate on the tested OS. This establishes no signature bypass and applies to the emulator trial. |
| Passing the first type gate exposes a second explicit App exclusion. | In a disposable emulator session, `EVO_APP_DEBUG_GATE_PATCH` temporarily changes `0x003b0794` to return success after boot and restores the original bytes before saving flash. The `0x004a5b00` breakpoint then sees success (`r0=1`), but `0x004e0796` is reached with internal type `18` and the transfer still returns `CN`. Disassembly at `0x004e06e4` compares the type with `18` and branches to this rejection. The resulting flash matches the unpatched rejected transfer byte for byte. | The ordinary `hh01/xfr/var` route deliberately excludes Apps after its general Archive check. This debugger patch is not guest-reachable and does not install or authenticate an App. App work must find another install path or an actual exploit of these checks. Emulator only. |
| The guest update path accepts the stock OS-and-app package and rejects a rehashed SmartPad mutation. | `tools/probe_update_package.py` sends the 4,147,548-byte stock package through `hh01/upd/pkg?bundle=1&prodnum=23&version=7.1.0.4421`; cold boot reaches Home. With one SmartPad payload byte changed and its SHA-256 TLV recomputed, the same path returns `IN` after all bytes and the end packet, leaves the OS and SmartPad headers erased in disposable flash, and cold boot reaches “Install OS & Apps.” Optional secure breakpoints reached verifier `0x100be010` and failure routine `0x100d8348` during the modified update; the latter held SmartPad record pointer `r4=0x002f4390`. | The update resource is a real package transport, but this modified package is not accepted. Rejection occurs after destructive flash changes in this emulator trial; do not send this candidate to hardware. The secure stops connect the failure to app validation, but do not establish a bypass. |
| A signed single-App image is not accepted by the tested update URIs. | `tools/probe_single_app_update.py` extracts the unmodified, signed 1,548-byte SmartPad image from the local package. The complete stock package with `bundle=1` is accepted and cold-boots to Home. SmartPad alone with `bundle=0` returns `PM` during upload, leaves the OS/App headers intact, and cold-boots to Home. SmartPad alone with `bundle=1` returns `IN` after transfer, erases both headers, and cold-boots to “Install OS & Apps.” The tested `hh01/upd/app` URI returns `PM` before altering those headers. | These tested requests do not provide a working App-only installer, even for a signed stock App. The `bundle=1` single-image candidate is destructive in disposable flash and must not be sent to hardware. This does not rule out every update URI or image format. |
| The tested App-only update requests fail at the URI decision before image validation. | `tools/trace_app_update_gate.py` sends the same stock signed SmartPad image on disposable emulator flash and stops at BSP `0x0014f9f2`. At this point `bundle=0` and `hh01/upd/app` each have `r6=2`, while the `bundle=1` package control has `r6=0`. The earlier complete transfers returned `PM` for the two App-only requests; this probe preserves the OS and SmartPad image headers. The `/upd/app` request has route code `r8=6`, while both `/upd/pkg` requests have `r8=0`. | Their rejection is already determined by URI parsing, before signature or image-content decisions. This narrows the tested transport routes but does not rule out another App installer or a different request format. Emulator only. |
| Tested update policy values do not bypass signature rejection. | A watch on the BSP's `policy` string reaches URI parser code at `0x0014f8f2`; it stores the parsed value at `0x20014d2c`. At `0x0014f9d0`, the parser treats values outside 1 and 2 as invalid. `tools/probe_update_policy.py` sends the rehashed SmartPad package with `policy=1`: after all 4,147,548 bytes, the guest returns `IN`, erases OS/App headers, and cold-boots to “Install OS & Apps.” With `policy=2`, both stock and modified full-package inputs return `NR` after 900 bytes and cold-boot to Home. The modified package with `policy=3` returns `PM` after 900 bytes and cold-boots to Home. Values 2 and 3 keep the OS and SmartPad headers. | Policy 1 does not relax authentication. Policy 2 stops before image validation in the tested state; policy 3 is rejected by the parser. These emulator trials provide no unsigned-App path; the policy 1 modified package must not be sent to hardware. |
| An oversized Archive record enables an out-of-record write within Archive in emulation. | `tools/validate_archive_wrap.py` builds native payloads through the existing Python entry. Request length `0xfffffff0` returns success and stores `0xfffffff8` in a record at `0x00ffffd4`. Write offset `0xffff0024` places `EVOR` at `0x00ff0000`; it remains after cold boot. A target at `0x0067f000` is not changed and produces Internal Error 22. Another probe clears an oversized record's live status from `0xff` to zero; cold boot still reaches Home. Neither version appears in the variable directory. | The service's length/offset arithmetic permits this selected Archive write but the tested out-of-Archive target was refused. This persists bytes, not code execution; the malformed record did not supply an autorun path. These probes are emulator-only and should not be sent to hardware. |
| A guest native payload can forge an archived Python record that survives cold boot. | `tools/validate_archive_forge.py` creates a legitimate source record through guest USB, allocates a giant record with stored length `0xffffffff`, then writes an exact copy into the scanner's next 44-byte header slot through the wrapped Archive service. After cold boot, the directory lists `BOOTMARK type=15 archived=true`. A read watch over its unique Python source marker does not fire during 700 million cold-boot cycles, while Home appears. | The Archive scanner accepts a guest-forged persistent record, but this Python source is not executed automatically during the observed boot. No unsigned app installation has been shown. Emulator only. |
| The native entry can write Archive bytes directly through the lower flash writer. | `tools/validate_archive_forge.py` calls `0x001038a8` with a complete, guest-created Archive record and no oversized allocation. The exact bytes appear in erased Archive flash and `BOOTMARK type=15 archived=true` appears after cold boot. A control call targeting erased `0x0067f000` outside Archive leaves the four bytes unchanged and returns failure. | This removes the length-wrap dependency for persistent Archive data, while retaining the tested out-of-Archive boundary. No boot-time code execution or app signature bypass follows from this result. Emulator only. |
| A type-byte change does not turn the archived Python record into a valid App. | On the directly forged record, cold boot reads its eight-byte data prefix through `0x004005ea`, called from the variable constructor at `0x00384abc`; the Python source marker itself is not read. `tools/validate_archive_forge.py` changes prefix byte 5 from `0x11` to `0x0b` in a guest-delivered direct write. The exact record survives a cold boot to Home, but the directory request returns `CN`. | The variable constructor dispatches on a type byte, but changing that byte alone is insufficient to make a usable App record or an autorun trigger. The next candidate needs a valid type-specific body and a demonstrated launch route. Emulator only. |
| A forged Archive record with consistent internal App type still does not install an App. | `tools/validate_archive_forge.py` changes both the record header type and data prefix to `0x12` (the OS's internal App type 18) and writes the exact bytes through the guest native Archive writer. Cold boot reaches the stock Home image. A read watch over its Python body marker does not fire; the user directory omits `BOOTMARK`, and type-11 App export for that name returns `CN`. | The type pair survives as data but does not yield an App tile, boot execution, or a usable App export. Its Python body is not a valid App body. Emulator only. |
| Ordinary Archive variable construction does not launch the tested Python or App bodies. | Static inspection of OS 7.1.0.4421 shows the constructor at `0x00384a5c` selects a type descriptor through `0x00399a10` and calls its initialization callback at offset `0x20` if present. Internal Python type 15 selects descriptor `0x00551120`, whose callback at `0x004f696c` only returns 2. Internal App type 18 selects descriptor `0x0054fdc8`, whose callback is null. The prior cold-boot read watches did not observe either forged record's source marker. | These type callbacks do not directly launch record bodies. A separate length-controlled stack copy in this constructor does permit the boot execution described next. |
| A guest-written Archive record executes Thumb code after a fresh emulator boot. | `tools/validate_boot_persistence.py` extends a guest-created record to 144 data bytes, sets its copy length to 108, and writes it through the native direct Archive writer. At `0x00384abc` the OS copies controlled bytes into a 52-byte stack frame. The record deliberately mismatches the stack guard and redirects the saved error handler pointer at stack offset 104 to Archive code at `0x00ffffb4`. On a boot without saved RAM, GDB reads `r12=85` at `0x00ffffb8`. A separate cold boot reaches the stock Home screenshot with zero resets, and a further fresh boot reaches the entry again. | Automatic native execution across repeated emulator RAM resets is demonstrated without assuming the guard remains stable. The saved stack layout and cleanup route are OS 7.1.0.4421 specific. Physical post-reset usability is unverified. This does not install or authorize an unsigned App. |
| The boot stack guard is populated during OS startup. | An emulator write watch at `0x2009c950` reaches `0x004f5a0e`, which copies `0x966ed49d` from `0x200f1c3c`. A separate watch reaches the source write at `0x004f5a20`; its caller invokes service `0x4e66fa` with a four-byte buffer. | The earlier guarded-return trial depended on this value remaining stable after reset. The committed error-unwind record intentionally mismatches it, so its emulator execution does not depend on that stability. The physical guard source has not been measured. |
| Boot execution can restore an unsigned native callback in an existing Home App slot. | The second case in `tools/validate_boot_persistence.py` guest-writes a 384-byte-data Archive record. Its boot entry at `0x00fffec4` rebuilds a RAM SmartPad record and points launcher slot `0x200a75e0` to it. After a fresh boot reaches Home, opening SmartPad stops in its Archive callback at `0x00ffff46`; an independent run displays the callback's blue panel with zero resets. No signed App image was transferred. | An unsigned Archive callback is usable through an existing Home tile after reset in the emulator. This replaces SmartPad's slot; it is not a separate installed App or a signature-verifier bypass. Hardware behavior remains unverified. |
| Launcher index 0 passes App enumeration but does not expose a Home tile. | The three checked lookup routines at `0x0039f546`, `0x003a2ee2`, and `0x0044b670` branch only for indices above 8, while the stock live table's index 0 is empty. The index-0 case in `tools/validate_boot_persistence.py` installs an Archive-backed record through guest code, then starts from flash without saved RAM. At `0x003827b4`, the enumerator has `r9=0` and accepts the record (`r0=1`); at `0x003827d2`, UI item allocation returned a nonzero pointer. Home still has the stock screenshot, and its selection screenshots for one through four Down presses match the stock-slot control, including the four-row wrap. A separate exploratory index-0 trial with a reused stock App ID also left Home unchanged. The Home UI maintains a separate 16-entry descriptor table at `0x200a73cc` with count 16 at `0x200a74f0`; its builder resets the count at `0x00486b7a` around 340 million emulator cycles, after the Archive boot hook around 301 million cycles. | A valid index-0 launcher record and allocated item are insufficient for a distinct Home tile. A separate App requires a later UI registration path or an extension of that fixed Home model, as well as an executable App image. Emulator only. |
| A seventeenth Home tile can dispatch to unsigned Archive code when RAM UI state is patched after initialization. | `tools/probe_home_ui_registration.py` starts from the guest-installed index-0 Archive record produced by `tools/validate_boot_persistence.py`. At `0x00486c32`, after Home builds its descriptor table, the emulator GDB stub copies the SmartPad descriptor to the seventeenth slot at `0x200a74d0`, changes its App event to index 0, and changes the count at `0x200a74f0` from 16 to 17. A fifth Home row becomes selectable. Pressing Enter on its new tile stops at the unsigned Archive callback `0x00ffff46` with zero guest resets. | The Home UI has capacity for a distinct tile and its App index-0 dispatch works. This control relies on a **host debugger RAM patch** after boot; the guest exploit does not yet perform that late UI registration. The callback still borrows SmartPad's UI routine and is not an independent App image. Emulator only. |
| The nonsecure SysTick vector is a candidate for a deferred Home registration hook. | At the index-0 enumerator breakpoint, GDB reads `VTOR=0x00100400`, `SysTick CTRL=7`, and vector 15 at `0x0010043c` contains Thumb handler `0x00100711`. The same register values remain in the saved Home state. A write watch on `0xe000ed08` from the index-0 breakpoint through a later Home cycle limit saw no VTOR write and zero resets. | This identifies an active interrupt and an interval in which the OS does not rewrite the observed VTOR register. It does **not** prove that a relocated vector table is accepted, that Archive code can safely chain the stock handler, or that a guest-installed deferred hook works. Emulator only. |
| A debugger-relocated SysTick vector can chain to the stock handler through Home. | `tools/probe_systick_chain.py` copies the 1,024-byte stock vector table to emulator RAM `0x20140000`, points vector 15 to a 24-byte counter handler at `0x20140400`, and sets VTOR to the RAM table in a saved emulator state. The handler increments `0x20140500` and tail-chains to `0x00100711`. The ensuing run reaches the stock Home screenshot with zero resets; the counter is 4,487 and VTOR still names the RAM table. An earlier trial at `0x200f8000` reset after the OS cleared that region at `0x0044a15e`; `0x20140000` was not written in the observed interval. | A chained deferred interrupt is feasible in this emulator state. The table and code were installed by **host GDB**, not by guest exploit code, and the chosen RAM address is not proven safe on hardware or across other OS activity. A guest-installed persistent vector and late Home UI patch remain unverified. |
| The guest boot exploit installs a chained SysTick vector on repeated fresh emulator boots. | `tools/validate_guest_vector.py` builds a 512-byte Archive record from the guest-generated record layout, installs it through the native direct Archive writer, and boots from flash without saved RAM. Its boot entry copies the stock vector table to `0x20140000`, sets vector 15 to Archive Thumb code at `0x00ffff95`, and changes VTOR. That code increments `0x20140500` before tail-chaining to the stock handler. Two independent fresh boots each reach the stock Home screenshot with zero resets, preserve the record, and observe 2,558 handler entries and the relocated VTOR. | The guest exploit now installs a deferred native callback that survives emulator RAM resets. The handler only counts ticks; it does not yet register the seventeenth Home tile. The fixed RAM address, interrupt behavior, and recovery path remain untested on physical hardware. |
| A guest-installed seventeenth Home tile survives repeated fresh emulator boots. | `tools/validate_guest_home_tile.py` guest-writes a 512-byte Archive record, then performs two boots from flash without saved RAM. The boot hook restores launcher index 0, a RAM SysTick vector, and a clone of the locale pointer table. Once Home's source and grid models each contain 16 items, the Archive ISR copies SmartPad's descriptor into each seventeenth slot, changes its event to App index 0 and its title ID to a new `EVOAPP` entry, and changes the grid to five rows. Both boots show a selectable fifth-row tile with `EVOAPP` at the top, 2,558 ISR entries, and zero resets. Pressing Enter stops at the Archive callback `0x00ffff06`; the callback draws its own green screen after both boots without calling SmartPad code. | This is a guest-reachable persistent Home launcher with an independent title and Archive callback in the emulator. The tile still uses SmartPad's icon; no independent App image was installed and no signature check was bypassed. The fixed RAM addresses and ISR timing have not been validated on hardware. |
| Simple RAM name edits do not change the new tile's Home title. | On a disposable copy of the validated Home state, GDB changed both seventeenth descriptor first words from `0x00552f50` (firmware bytes `SMART`) to a RAM `EvoApp` string. Separate controls changed the index-0 launcher record's name pointer at `0x2009c7a4` to that string, both after Home initialization and at the `0x00486b7a` builder breakpoint. Another early control replaced the RAM `SmartPad` copy at `0x2009c88c`. Each control reached Home with zero resets, but selecting the fifth-row tile retained the same `SMARTPAD` screenshot SHA-256 (`5061a2ad...9c65906d`). Read watches on the two firmware strings and the RAM name copy did not fire during fifth-row navigation. Evidence is under ignored `.build/boot-persistence-2f1u27wd/guest-vector-mrqy07ei/`. | These specific fields are not sufficient to rename the visible tile at the tested points. They do not identify the title's true source; a widget creation or render trace is needed. All edits were host debugger controls, not guest payload changes. Emulator only. |
| Patching the index-0 launcher name immediately after boot record creation still leaves the fifth tile labeled SmartPad. | On a disposable copy of the guest-installed flash, a breakpoint at `0x00fffe62` stopped inside the Archive boot hook just after it installed the launcher record, at 300,986,451 cycles. GDB changed the record name pointer at `0x2009c7a4` from `0x005c64ba` to a RAM `EvoApp` string at `0x20140600`, then saved the state. A read watch caught the patched pointer at `0x003827be` (310,160,256 cycles), followed by a read of the new string at `0x00454f34` (310,160,295 cycles). The pointer and string still held the patched values at Home, and the run had zero resets. Selecting the fifth tile nonetheless produced the same `SMARTPAD` screenshot SHA-256 (`5061a2ad...9c65906d`). The corresponding ignored evidence is `name-boot*` in the guest-vector directory above. | The OS consumes the changed launcher name, but the fifth tile's visible title comes from another UI source in this test. This host debugger control is emulator-only and does not produce an independent App identity or signed-image bypass. |
| Home title resource IDs can be extended through a guest-installed RAM locale table. | A read watch on the fifth grid entry's second word stopped at `0x003af138`, where Home loads its low half as title ID `0x0df8` and calls `0x004546a8`; that routine indexes a pointer table selected through RAM address `0x200a7f98`. The stock table at `0x005165bc` maps that ID to flash string `SMARTPAD`. The initial GDB control appended `EVOAPP` at `0x1a79` after copying 6,777 pointers, and Home displayed the custom title. Later Python execution exposed that `0x1a79` is an existing Python format-string ID and the original clone address was reused by Python. The corrected guest hook copies all 21,675 stock pointers to `0x2012a000`, appends its title at the first empty slot `0x54ab`, and selects that table for Home. The App and ordinary Python now run together in the emulator. Evidence: ignored `.build/second-app-probe-5ibhdfic` for the fault and control, and `.build/layout-gc-recovery-uyjq3zd8` for the corrected integrated run. | The custom tile still borrows SmartPad's icon. The larger RAM clone and ID are tied to OS 7.1.0.4421; other apps, physical hardware, and long-term RAM safety remain unverified. |
| A guest-installed unsigned native App image runs from Archive flash after two fresh emulator boots. | `tools/build_unsigned_app_image.py` constructs a 1,140-byte MCUboot-shaped image at `0x00fffa54` with a 64-byte header, an App ID `0xb9` record at `0x00fffa94`, native callbacks, a matching SHA-256 TLV, and no signature TLV. `tools/validate_unsigned_archive_app.py` embeds it in a 1,536-byte holder copied from a guest-created archived Python record, then uses the guest direct Archive writer to place that holder immediately above the persistent boot-hook record. On each of two boots without saved RAM, the hook registers that image record at launcher index 0, the fifth Home tile shows `EVOAPP`, Enter reaches callback `0x00fffad4`, and the image paints its own blue and orange screen. Both boots have zero guest resets, and the original SmartPad tile matches its control. The signed OS and stock App flash region `0x00380000..0x00680000` is byte-identical to baseline after installation. | An independently built unsigned image with an App launcher record executes through the exploit in the emulator. It is registered after secure boot, not installed by the OS updater; the signature verifier has not accepted it or been bypassed. Physical behavior is unverified. |
| A relocated SmartPad image without its signature opens from Archive after fresh boots. | `tools/relocate_stock_smartpad.py` extracts the pinned stock SmartPad image, rebases 39 direct OS calls, two tail jumps, and four internal pointers, changes its App ID to `0xb9`, recomputes its SHA-256 TLV, and drops the key-hash and 384-byte signature TLVs. `tools/validate_unsigned_archive_app.py --stock-smartpad` guest-installs the 1,124-byte result in the Archive holder. On each of two fresh emulator boots, the extra Home tile reaches Archive callback `0x00fffae0` and its opening screenshot has the same SHA-256 (`4272f3c6...fcea016a`) as stock SmartPad. A `Y=` press sends token `0xe0c8` to the relocated callback and returns to the same Home screenshot as stock. After two further archived transfers, a fresh boot still registers the image and reaches its callback. The signed OS and stock App flash bytes remain unchanged. | Actual SmartPad App code runs from the signature-free Archive image in this emulator test. The hook registers it after secure boot; this does not prove OS updater installation, verifier acceptance, full App feature parity, or physical behavior. |
| An original unsigned native App can be built and guest-installed through the Archive hook. | `tools/build_unsigned_app_image.py` now accepts a source file, name, and App ID. `payload/evo_color_app.c` draws blue on launch, red after Up token `0xe004`, and requests Home on `Y=` token `0xe0c8`. The validator's `--native-source` mode guest-installs its App image and boot hook. Two fresh emulator boots reach its Archive callback and display the same blue opening screenshot. A separate Up input displays red, and `Y=` returns to the stock Home screenshot, all with zero guest resets. The holder and two later archived variables remain listed after further fresh boots. | This is a functional original App using the unsigned post-boot launcher route in the tested emulator. It does not establish an OS-managed App install or physical behavior. |
| The original App installer refuses mismatched OS code and occupied Archive targets before writing. | `payload/archive_install_unsigned_app.S.in` checks four pinned OS/stock-App words and both fixed Archive write ranges. The full EvoColor validator installs and launches the App after two fresh emulator boots, Up input, `Y=` quit, and repeated Archive transfers. Its negative trials run the generated installer against an occupied target and a deliberately wrong expected OS instruction. The Python shell shows `NATIVE 45` and `NATIVE 44`, respectively, with Archive unchanged. `--installer-output` exports the corrected original-code candidate at `deliver/EvoColorCandidate.py` (SHA-256 `ea53cbce...4eb8e20b9`); the completed rerun is in ignored `.build/unsigned-archive-app-betftx6q`. | These checks reduce accidental writes for the tested layout. They do not prove every OS byte, make the write atomic, or establish hardware safety. The candidate remains emulator-validated only; no OS updater signature check has been bypassed. |
| The guarded installer also launches relocated stock SmartPad. | Running `tools/validate_unsigned_archive_app.py --stock-smartpad` with the guarded installer produced ignored evidence under `.build/unsigned-archive-app-_k3urftj`. Its signature-free SmartPad image SHA-256 is `fcfc835b...5a9d1bd8`; two fresh emulator boots reached the Archive callback and showed the stock opening screen SHA-256 `4272f3c6...fcea016a`. The relocated `Y=` quit matched stock. Both occupied-Archive and wrong-OS preflight trials refused to write Archive. The generated Python installer SHA-256 is `a5ed6170...e9a4f52` and remains local under ignored `.build/`. | The new preflight does not break the tested real SmartPad code path in the emulator. It still does not authorize an App through the OS updater, prove full SmartPad behavior, or establish physical operation. |
| The Archive iterator can resume after the boot hook and enumerate lower records. | Raw image bytes at `0x00ffe000` made an earlier 9,003-byte archived Python transfer return `FL`. Placing the image inside a guest-derived 1,536-byte holder at the top of Archive permits a 9,002-byte transfer and leaves both exploit records intact. Initially the transferred `PADTEST` record was absent from the directory because the malformed boot record's error exit stopped iteration. A breakpoint before construction of the boot record showed `r5=0x00fff9a8`, `r6=2`, and `r4=0x200f2320`; the unwind changed those registers. The revised hook restores the current header and container, obtains the record count through `0x00382714`, and resumes at `0x00382536`. The validator then lists `APPIMG`, `PADTEST`, and a second archived `MOREPAD` record, and registers the unsigned image after another fresh boot. | The tested emulator layout supports these repeated allocations and a subsequent boot. The continuation uses OS 7.1.0.4421 addresses; Archive cleanup and physical behavior remain unverified. |
| The original unsigned App survives variable replacement, larger transfer, and explicit deletion. | `tools/validate_archive_mutations.py` starts from the completed EvoColor emulator image, replaces the 9,002-byte `PADTEST` archived program, transfers a 39,999-byte `BIGPAD` program, and deletes both with guest USB `hh01/del/var`. The directory first lists one of each variable and then omits each deleted name while retaining `APPIMG`. Each deletion changes only one Archive status byte (`0x00ffd408`, then `0x00ffb090`) from `0xff` to zero; the App holder and hook bytes and the signed OS/App region match their pre-transfer copies. A fresh boot without saved RAM registers the App, reaches its callback, and shows the same EvoColor opening screenshot SHA-256 (`b80f44c8...d20497ca0`). | This extends emulator durability evidence to replacement, a larger allocation, and two explicit deletions. Those deletions only mark records inactive; Archive compaction, physical RAM reset, and OS-managed installation remain unverified. |
| Explicit `GarbageCollect` preserves the tested unsigned Apps after reclaiming deleted Archive records. | The extended `tools/validate_archive_mutations.py` selects `GarbageCollect` in the guest Catalog, confirms the OS's “COLLECT GARBAGE?” prompt, and reaches its Done screen on disposable flash after the two deletions. In both the original EvoColor and relocated SmartPad trials, 58,233 bytes in lower Archive change while the App holder, boot hook, and signed OS/App region remain byte-identical. The subsequent cold boot has zero guest resets, lists `APPIMG` but neither deleted program, registers the Archive App record, and reaches its callback. The opening screens match their pre-compaction controls: EvoColor SHA-256 `b80f44c8...d20497ca0`, SmartPad SHA-256 `4272f3c6...fcea016a`. | This verifies one real OS compaction cycle for each image in the emulator, including actual relocated SmartPad code without its signature. It does not establish arbitrary compaction layouts, physical reliability, or an OS-managed App installation. |
| Relocated SmartPad also survives a second Archive compaction cycle. | `tools/validate_repeat_compaction.py` starts from the first SmartPad compaction's saved flash, transfers a 24,001-byte `CYCLETWO` archived program, confirms its directory entry, then deletes it through guest USB. Only its status byte at `0x00fff780` changes during deletion. A second guest `GarbageCollect` reaches its Done screen and changes 24,079 lower-Archive bytes while preserving the App holder, hook, and signed OS/App region. A fresh boot has zero guest resets, lists `APPIMG` without `CYCLETWO`, registers the App record, reaches the relocated callback, and reproduces SmartPad's opening screenshot SHA-256 `4272f3c6...fcea016a`. | This establishes two sequential OS compactions for one signature-free SmartPad image in the emulator. It does not prove arbitrary Archive layouts, indefinite endurance, physical operation, or updater-based installation. |
| The OS's own Reset RAM action preserves and relaunches the unsigned SmartPad App. | `tools/validate_ram_reset_menu.py` starts from the two-compaction SmartPad flash, opens `2nd`+`TOGGLE` → `7:Reset` → `1:All RAM...` → `2:Yes`, confirms the `RESET RAM?` and `RAM Cleared` screens, and observes one guest-requested system reset. Signed firmware and all Archive bytes are identical across the RAM reset. After dismissing the cleared screen, the launcher points to `0x00fffa94`; the relocated SmartPad callback at `0x00fffae0` is reached, and its opening screenshot remains SHA-256 `4272f3c6...fcea016a`. Reproducible evidence is under ignored `.build/ram-reset-menu-pn58vlsn`. | This is stronger emulator persistence evidence than a host-initiated cold boot alone. It does not verify the reset behavior or installation on physical hardware and does not pass OS App signature validation. |
| An unsigned App can coexist with a user program archived before installation in one shifted layout. | `tools/probe_prefilled_archive_app.py` first sends `USERKEEP`, whose guest header occupies `0x00ffffd4`; the subsequent guest holder header moves to `0x00ffff64`. It builds a SmartPad holder and forged boot record below that program, passing `EVO_ARCHIVE_RECORDS_ABOVE=2` to the hook. The first trial used the old count of 1, entered the hook, advanced into erased Archive at `0x00382516`, and reset twice instead of reaching Home. With count 2, a fresh boot lists `USERKEEP` and `APPIMG`, registers the shifted App, and opens relocated SmartPad with the stock screenshot SHA-256 `4272f3c6...fcea016a`. A later `AFTERAPP` transfer remains listed after another fresh boot. The guest `Reset RAM` action reports one system reset and preserves Archive and signed firmware; SmartPad registers and opens again. Evidence: ignored `.build/prefilled-archive-app-1ng4glmc`. | This validates one preexisting and one later archived program, not arbitrary Archive layouts. The installer is generated for the observed addresses in a disposable emulator copy; it is not a generalized or hardware-tested installer, nor an OS signature bypass. |
| The shifted installer builder also works with two and three preexisting user programs in the tested fixtures. | The probe now appends `USERKEEP`, `USERNEXT`, and optionally `USERTHRD` through guest USB, derives each next Archive header from the guest-written length, and sets the hook's records-above count to the number of user records plus the App holder. With two programs, the holder header is `0x00fffdfc`; with three, it is `0x00fff948`. In both trials, all earlier records and a later `AFTERAPP` program remain listed after fresh boot and guest Reset RAM. The unsigned SmartPad record registers, its opening screenshot matches SHA-256 `4272f3c6...fcea016a`, and Reset RAM preserves Archive and signed images. The refactored one-program regression also passes. Evidence: ignored `.build/prefilled-archive-app-2n1v990s`, `.build/prefilled-archive-app-0stz05bx`, and `.build/prefilled-archive-app-4qizbwst`. | The tested 1–3 fixtures support deriving offsets and iterator count from actual guest records. This does not yet read an arbitrary physical calculator's Archive layout, handle every record type or fragmentation pattern, or demonstrate an OS-managed App signature bypass. Emulator only. |
| A native read-only diagnostic reports the tested Archive placement inputs inside the calculator Python app. | `payload/archive_layout_probe.S` follows the `2TE#` header chain from `0x00ffffd4`, checks two pinned OS words and record bounds, and writes its count, next header address, and status only into its own SRAM payload. `deliver/ArchiveLayout.py` prints `ARCHIVE 42 status count address`. `tools/validate_archive_layout_probe.py` exercises zero through three guest-created user programs; the displayed counts are 0–3 and addresses are `0x00ffffd4`, `0x00ffff64`, `0x00fffdfc`, and `0x00fff948`, matching guest-written headers. Archive bytes remain unchanged. A disposable host-mutated flash with one non-erased byte in the 2,136-byte prospective holder and hook footprint reports status 4; its Archive bytes remain unchanged. Evidence: ignored `.build/archive-layout-probe-aak4906d`. | This is a layout observation and preflight aid, not an installer. The active-record chain cases are simple; other fragmented layouts and physical hardware remain untested. Status 0 checks the candidate range but does not prove the full OS identity or guarantee installation. No unsigned App was installed by this diagnostic. |
| The diagnostic refuses a guest-retired Archive record. | The expanded `tools/validate_archive_layout_probe.py` deletes `USERNEXT` through guest USB after three archived programs. Only its status byte at `0x00ffff68` changes from `0xff` to zero. `ArchiveLayout.py` reports status 5 after the first live record and leaves Archive and signed-image bytes unchanged. The four active-record screenshots and occupied-range status 4 still match their controls. Evidence: ignored `.build/archive-layout-probe-a0y99jng`; native payload SHA-256 `0a03cb27...5b5f17`. | The scanner refuses this unsupported inactive-record layout instead of treating a physical header count as the OS's active iterator count. Other fragmentation patterns and physical hardware remain untested. |
| A diagnostic-derived installer creates a signature-free native App alongside existing user programs. | `tools/build_layout_app_installer.py` parses a status-0 `ARCHIVE` line and uses two guest-derived record seeds to build a relocated holder and boot hook. The installer checks OS words, recounts live headers, verifies the next address, and checks both target ranges before writing. `tools/validate_layout_app_installer.py` tested EvoColor with one, two, and three preexisting archived programs: a fresh boot registers the new App record, the opening screen is SHA-256 `b80f44c8...d20497ca0`, and guest `Reset RAM` preserves Archive and relaunches it. With three programs, the same builder also relocates stock SmartPad code from the local bundle; its opening screen is SHA-256 `4272f3c6...fcea016a` after boot and Reset RAM. A fourth archived program added after diagnosis makes each tested installer return `NATIVE 46` with Archive and signed firmware unchanged. Evidence: ignored `.build/layout-app-installer-1c09vxe5`, `.build/layout-app-installer-zgke9i_d`, `.build/layout-app-installer-lpt_nylg`, and `.build/layout-app-installer-cbkjsmy9`. | This is an emulator-validated layout-specific post-secure-boot App registration path. The runtime checks reduce stale-layout writes but do not make the two writes atomic, cover arbitrary Archive state, verify physical operation, or cause the OS updater to accept unsigned Apps. |
| Guest GarbageCollect can recover the tested deleted-record layout before installing an App. | `tools/validate_layout_gc_recovery.py` provisions fresh emulator flash, archives three Python programs through guest USB, and deletes the middle one. Only its status byte at `0x00ffff68` changes. The guest Catalog `GarbageCollect` reaches its confirmation and Done screens, preserves signed-image bytes, and leaves `USERKEEP` and `USERTHRD` listed. `ArchiveLayout.py` then reports `ARCHIVE 42 0 2 16775856` without changing Archive. The derived EvoColor installer reports `NATIVE 42`; cold boot and guest `Reset RAM` both register the App and reproduce opening-screen SHA-256 `b80f44c8...d20497ca0`. The guest directory lists `APPIMG` with both surviving user programs. A newly transferred `print(123)` program runs without a reset, EvoColor opens again afterward, Python still runs after guest `Reset RAM`, and stock EasyData reaches the same menu as the unmodified control. Evidence: ignored `.build/layout-gc-recovery-ayoftvi1`. | One emulator deleted-record and compaction case. Other fragmented layouts, physical hardware, and OS updater installation remain unverified. |
| A second status-0 installer is refused while one unsigned App already occupies launcher index 0. | On disposable emulator flash with EvoColor installed, `ArchiveLayout.py` reports a physical status-0 chain with four headers. Before the guard, another layout-derived installer returned `NATIVE 42` and wrote a second holder and hook, but cold boot still pointed launcher index 0 to the first App and the guest directory listed only one `APPIMG`. The corrected `check_layout` rejects existing `APPIMG` or `BOOTMARK` record names before either flash write. `tools/validate_layout_app_installer.py` reran relocated SmartPad with three preexisting programs and verified `NATIVE 46` for a second App attempt, with Archive and signed-image bytes unchanged. Evidence: ignored `.build/layout-app-installer-1mjlisie`. | The current hook registers one extra App. Multiple simultaneous unsigned Apps still require a new launcher and Home registration design; no second App was shown running. Emulator only. |
| The audited launcher table has one free slot before an unsigned App and none afterward. | `tools/probe_launcher_capacity.py` read live RAM from a stock Home state and a fresh boot with the ten-record EvoColor candidate installed. In the stock state, slot 0 at `0x200a75c0` was zero and slots 1–8 exactly matched the pinned firmware's Conics, EasyData, Inequalz, PolyRoot, SysSolve, Python, Transfrm, and SmartPad records. With EvoColor, slot 0 was its Archive record `0x00fc3a58`; the signed slots were unchanged and no bounded slot remained free. The audit checks three launcher lookup paths that compare indices with 8. Evidence: ignored `.build/multi-app-probe/launcher-capacity.json` and `evocolor-launcher-capacity.json`. | This is a live saved-emulator-state check plus bounded static paths, not a proof that every OS path uses the same table. A second unsigned App needs a verified dispatcher through slot 0 or a separate installation route that preserves stock Apps. Physical RAM was not inspected. |
| Two complete unsigned App images execute behind one Archive hub in the emulator. | `tools/build_multi_app_installer.py` placed an EvoHub image and separate EvoColor and EvoTwo MCUboot-shaped images in one 4,096-byte holder, each with a matching digest and no signature TLV. Only EvoHub occupied launcher index 0. `tools/validate_multi_app_installer.py` reached each child's callback breakpoint from Up or Down on the single hub tile, matched their distinct screens, returned Home with `Y=`, reopened each after exit, and matched both child screens after guest `Reset RAM`. The three archived fixture programs, signed images and launcher slots 1–8 were preserved; stock EasyData reached its control menu before and after the reset, and ordinary Python still ran. Evidence: ignored `.build/multi-app-validator-7ks633r9/summary.json`. | The children are invoked by the hub and have no independent Home tiles or OS launcher registrations. The hub uses a fixed RAM selection word and has not been tested on hardware or with relocated EasyData as a child. No OS signature verifier acceptance is shown. |
| EvoColor and relocated signature-free SmartPad coexist behind the hub in the emulator. | `tools/build_multi_app_installer.py --stock-smartpad-child` embedded the original EvoColor and relocated stock SmartPad images in the same holder. A first synthetic launch event reached the SmartPad callback but left the hub menu visible. Copying the real OS launch event and output pointer into the hub's RAM scratch area let the Down selection open SmartPad's control screen SHA-256 `4272f3c6...fcea016a`. `tools/validate_multi_app_installer.py --stock-smartpad-child` reached both child callback breakpoints; both children quit with `Y=`, reopened after their respective exits, and reproduced their screens after guest `Reset RAM`. An ordinary Python `print(123)` program ran, stock EasyData reached its menu before and after reset, and signed slots/images and three archived programs remained unchanged. Evidence: ignored `.build/multi-app-validator-xjx7y8vu/summary.json`. | Both images run through the one hub tile; SmartPad is not separately registered with the OS launcher. Only the opening and quit paths were checked for the relocated SmartPad child. Hardware behavior, long-term RAM scratch safety, and OS verifier acceptance remain unverified. |
| Stock EasyData remains usable with the persistent unsigned-App hook. | From the pinned local firmware, `tools/audit_launcher_registry.py` reports an EasyData body of 97,548 bytes and 97,664 bytes through its SHA-256 TLV. On disposable emulator flash, Home row 4 column 2 launches the stock signed EasyData with or without EvoColor installed. The “NO SENSOR” opening screen matches byte for byte (SHA-256 `f6d2235f...ee4e7b82`), and pressing Enter reaches the same EasyData menu (`005fac45...2c8adeb73a97a92bbc38`) with zero resets. The menu still matches after guest `Reset RAM`; it also matches with a larger original unsigned App installed. Evidence: ignored `.build/easydata-compat-k4m8f0vk`. | This is stock signed EasyData compatibility in the emulator without a sensor. It does not show EasyData relocated, signature-free, collecting data, or running on hardware. |
| A larger original unsigned App image launches from Archive. | `tools/build_unsigned_app_image.py` now grows the MCUboot body to hold compiled native code; `tools/build_layout_app_installer.py --holder-size` grows its Archive holder while keeping the 1,536-byte default output byte-identical. A position-independent EvoColor variant with 1,500 executed NOPs compiles to a 3,328-byte body inside a 4,096-byte holder. `tools/validate_layout_app_installer.py` guest-installs it alongside three archived programs; it opens with the expected EvoColor screen, survives guest `Reset RAM`, and refuses stale or second-App installation before flash writes. The reproducible `--large-probe` mode generated the source fixture and passed the same checks. Evidence: ignored `.build/layout-app-installer-jm_93oi1` and its compiler output `.build/layout-app-build-wex9__ng`. | This validates a 4,096-byte holder in the emulator, not the whole allowed size range. The EasyData image is much larger and still needs segmented installation and relocation. Hardware is untested. |
| A dense original unsigned App at EasyData image scale survives a RAM reset. | `tools/build_segmented_app_installer.py` built a 98,304-byte Archive holder with a 97,792-byte EvoColor body padded with non-erased `0xa5` bytes, and split the write into twelve 8,192-byte data stages, a holder header stage, and a boot record stage. `tools/validate_segmented_app_installer.py` transferred and ran all 14 Python stages through the guest on disposable emulator flash. It checked each exact flash range, the final image hash, preservation of three preexisting archived programs and signed firmware, then launched the added App after cold boot and guest `Reset RAM`. Evidence: ignored `.build/segmented-easydata-size-dense/manifest.json` and `.build/segmented-app-validator-hc8naynx/summary.json`. | This proves staged capacity for original EvoColor in the emulator. The stock EasyData code and its internal pointers and branches are not yet relocated; stage failure recovery and physical writes remain unverified. |
| Relocated SmartPad opened from an unsigned Archive image on the owner's calculator after Reset RAM. | Windows enumerated `USB\\VID_0451&PID_E018` as TI-84 Evo; the owner read OS `7.1.0.4421`. Both read-only diagnostics printed `ARCHIVE 42 0 10 16531352`, including the 98,904-byte span scan. A synthetic ten-record emulator layout at that exact next-header address launched relocated SmartPad and survived Reset RAM. The byte-identical `SmartPadCandidate10.py` printed `NATIVE 42` on hardware. After ordinary off/on, `BootState10.py` read both Archive headers but launcher pointer 0 and stock VTOR. After the owner's `Reset RAM`, an `EVOAPP` tile appeared and opening it looked like SmartPad. The tile disappeared after exit while a second boot-state read showed launcher pointer `16530008` and VTOR `538181632`. Evidence: [hardware log](HARDWARE.md), ignored `.build/hardware-layout-candidate-s1csoo5t`, and `.build/hardware-usb-detection-2026-12-27.json`. | This is owner-reported physical launch of signature-free relocated SmartPad code after RAM reset, not a hardware instruction trace or OS-managed App installation. The first Home hook failed to keep the tile visible after App exit. Other layouts and complete SmartPad feature parity remain unverified. |
| The Home tile loss after App exit reproduces and is fixed on hardware. | On the old ten-record emulator flash, `Y=` exit left source and grid counts at 16, the seventeenth source word nonzero, the launcher pointer at `0x00fc3a58`, and VTOR at `0x20140000`; a subsequent four-Down Enter did not reopen SmartPad. The SysTick hook's nonzero-slot guard prevented reinsertion. Removing that guard let the same ten-record trial reopen SmartPad after exit and after Reset RAM. `tools/validate_smartpad_reinstall.py` retired exactly two old status bytes, guest-compacted Archive, recovered the original layout, installed the corrected candidate, and verified reopen and Reset RAM. On hardware, the retired 500-byte AppVar was preserved through two exported RAM lists, OS GarbageCollect restored `ARCHIVE 42 0 10 16531352`, the corrected installer returned `NATIVE 42`, and the owner saw SmartPad open after `Reset RAM`, quit with `Y=`, and open again. Evidence: [hardware log](HARDWARE.md), ignored `.build/hardware-layout-candidate-zexduy84`, and `.build/smartpad-reinstall-9lnbizzd`. | The corrected single-App hook is emulator validated and has an owner-reported physical reopen after one RAM reset. This is not a hardware instruction trace, full SmartPad feature validation, or OS-managed signature acceptance. |
| An original unsigned EvoColor candidate passes the synthetic ten-record hardware layout in the emulator. | `tools/validate_hardware_layout_candidate.py --original-evocolor` guest-created ten synthetic archived programs ending at the previously reported free address `16531352`, then installed the source-built `deliver/EvoColorCandidate10.py` image with no signature TLV. Its selected Home tile displayed `EvoColor`; opening showed the expected blue screen, Up changed it to red, `Y=` returned Home, and the tile reopened after exit and guest `Reset RAM`. A repeated install returned `NATIVE 46` with Archive unchanged. The ten programs and signed images remained byte-identical. The candidate hash is `3f64b9b7...171e20aaf0`; evidence is ignored `.build/hardware-layout-candidate-io0sar44/summary.json`. | This tests count and free address, not the calculator's full Archive contents. SmartPad currently occupies the physical target; EvoColor has not been run on hardware and cannot be installed there without retirement, compaction, and a fresh layout check. |
| A relocated signature-free EasyData copy reaches its stock no-sensor menu in the emulator. | `tools/relocate_stock_easydata.py` copies the pinned 97,664-byte image through its hash TLV, changes App ID to `0xb9`, rebases 77 in-image pointer words and 1,243 reachable direct OS branches, rehashes, and drops the signature TLV. The final two TBB branches have four and six entries, bounded by the preceding OS comparisons. The 14-stage Archive installer wrote the updated image on disposable flash with three preexisting archived programs. Its added tile reached the same “NO SENSOR” screen SHA-256 `f6d2235f...ee4e7b82` and the same Enter menu SHA-256 `005fac45...2c8adeb73a97a92bbc38` as stock signed EasyData, before and after guest Reset RAM. The final stage refused a host-simulated missing data stage before writing its boot record. Evidence: ignored `.build/segmented-stock-easydata-resolved/manifest.json` and `.build/segmented-app-validator-_vdhywmm`. | This is actual stock EasyData code running from an unsigned Archive copy in the emulator. The static walk has no unresolved table branches; sensor collection, full App behavior, hardware EasyData, and OS updater acceptance remain unverified. |
| A staged App write resumes only a verified word-aligned prefix in the emulator. | The rebuilt `tools/build_segmented_app_installer.py` compares each four-byte target word with its intended payload, then checks that every word in the remaining suffix is erased before calling the flash writer at that suffix. It reads the entire stage back before returning success. `tools/validate_segmented_app_installer.py` reran a complete stage as a no-op, resumed a host-seeded 4,096-byte exact prefix of an 8,192-byte stage, and refused a host-seeded partly programmed word with `NATIVE 45` and no Archive change. The full 14-stage relocated EasyData trial then matched the stock no-sensor screen and menu before and after guest `Reset RAM`; signed images and three archived programs remained byte-identical. Evidence: ignored `.build/segmented-stock-easydata-readback/manifest.json` and `.build/segmented-app-validator-ykwtiwc6/summary.json`. | This proves the tested prefix pattern on disposable emulator flash. Arbitrary interrupted words, power-loss timing, physical flash behavior, and a ten-record hardware EasyData layout remain unverified. |
| The copied grid entry calls a stock icon provider during navigation. | A read watch on the seventeenth entry at `0x200e6480..0x200e6490` stopped at `0x003af12c` when the UI read its last word, `0x004d7705`. The code calls that Thumb pointer at `0x003af150`; the saved return state held `r0=0x00534252`, which addresses stock icon data. Watches on the entry's first word saw no read during the same four-Down navigation. Evidence states `watch-grid.state` and `widget-return.state` are under the ignored guest-vector directory above. | The last word supplies this tile's stock icon asset in the observed UI path. An independent icon would require a suitable guest asset and provider. This does not produce an installable App image. Emulator only. |
| An original custom Home icon displays on the independent EvoColor tile in the emulator. | `tools/home_icon.py` encodes a 64×64 indexed RGB565 PNG or an original cyan-diamond example. Its decoder round-trips four stock OS assets exactly. `build_segmented_app_installer.py --example-custom-icon` placed the 318-byte example in an Archive holder and pointed the seventeenth tile at a tiny Archive provider. The SysTick tail jump needed four-byte alignment after the added write. `probe_stacked_original_app.py` compared all 4,096 displayed pixels to the encoded asset after cold boot and after each of two guest Reset RAM cycles; both EvoColor and unsigned SmartPad opened. Evidence: ignored `.build/stacked-original-app-bx6lg05c/summary.json` and its `custom-icon-*.png` screenshots. | This proves an independently drawn tile icon in the synthetic twelve-record emulator layout. The current physical Archive has fourteen records, and no custom-icon installer was transferred to hardware. A physical migration must use a fresh layout and preserve installed data. |
| Certificate update resources are recognized but did not accept the tested bytes. | BSP URI parser code around `0x0014f612..0x0014f6b0` recognizes `devcert`, `dbgcert`, `revcert`, and `testcert`. On separate disposable flash copies, each resource returned `FL` after 4,500 bytes of the stock OS package. `tools/probe_certificate_route.py` sends stock-package prefixes to `devcert`: 2,048 bytes return `IN` at the end packet, while 2,050 and 2,304 bytes return `FL` at the end packet. OS and SmartPad headers stay intact in all three trials. A separate 4,096-byte trial returned `FL`, retained those headers and Archive, and cold-booted to stock Home with zero resets. BSP setup at `0x0014fbc8` stores `0x800` in a transfer structure; its precise role in the response change is not yet proven. The local `.84b2` contains no separate certificate file. | These inputs are invalid package prefixes, so the response difference does not establish a certificate format, an exact accepted length, or a development-mode bypass. The certificate handlers warrant format and authorization analysis before another install attempt. Emulator only. |
| The `devcert` transfer has a secure 2,048-byte capacity check. | A disposable-flash boundary test using invalid stock-package prefixes returned `IN` on the end packet for 2,047 and 2,048 bytes, and `FL` during transfer for 2,049 and 2,050 bytes. OS and SmartPad headers stayed intact. In the secure transfer routine, `0x100d93b6` compares accumulated bytes with `0x800` and `0x100d93c6` rejects a larger amount. `tools/probe_certificate_route.py` checks the observed boundary. An earlier BSP `0x800` store at `0x0014fbc8` was not reached by a transfer breakpoint, so it is not the proven check. | This is a transfer capacity, not a valid certificate length or format. `IN` at or below the limit still rejects the invalid payload. Emulator only. |
| Certificate URI selection is distinct from certificate content validation. | In the tested BSP image, the parser at `0x0014f612..0x0014f6b0` compares the `devcert`, `dbgcert`, `revcert`, and `testcert` strings. Their branches set route codes 2, 3, 4, and 5 respectively (`0x0014f800`, `0x0014f81c`, `0x0014f820`, `0x0014f6ae`). The later path at `0x0014fa54` singles out route code 2 while preparing an update event. `tools/probe_certificate_route.py` also stops a guest `devcert` USB request at `0x0014f800` before any payload bytes are sent. | Recognition of `devcert` and its transport buffer does not establish its payload schema or any authorization state change. The content verifier or certificate installer still needs to be identified and tested with a structurally valid input. Emulator only. |
| Changing the tested `devcert` URI query does not accept invalid certificate bytes. | Disposable guest USB requests sent the same 2,048-byte stock-package prefix to `hh01/upd/devcert`, `...?bundle=1`, and `...?version=7.1.0.4421`; all returned `IN` on the end packet after 2,048 bytes, like the combined-query probe. A breakpoint at `0x0014fa54` did not stop the bare-URI trial. Saved trials are under ignored `.build/certificate-route-qy1eqzx4/uri-*`. | The existing rejection is not explained solely by these tested query forms. These bytes are not a certificate, and the observations do not locate the content verifier or rule out other URI semantics. Emulator only. |
| The tested certificate bytes reach a secure copy path. | After a rejected 2,048-byte `devcert` transfer, the submitted prefix remains in emulator RAM at `0x20037618`. A guest transfer read watch near the end of that buffer stops at secure `0x100c88ce`, inside a memory-copy routine, while its registers show a nonsecure source near `0x20037d18` and a secure RAM destination near `0x30004fd8`. The saved secure stack includes return address `0x100b6b95`; code at `0x100b6b90` calls the copy routine. `tools/probe_certificate_route.py` now checks the watchpoint. | This proves the transfer reaches secure memory handling, narrowing the content-verifier search. The observed copy is not itself certificate parsing or authorization, and the invalid input still returns `IN`. Emulator only. |
| The certificate end packet reaches a secure finalizer. | The `devcert` transfer of 2,048 invalid bytes stops at `0x100d9436` after all bytes are sent. The secure routine's branch for route codes 2–5 calls `0x100bb0b0` there; nearby code at `0x100d93b6` enforces the capacity above. `tools/probe_certificate_route.py` now checks this breakpoint. Static disassembly of `0x100bb0b0` shows further calls at `0x100cc6ac`, `0x100bd290`, `0x100cc610`, and `0x100cc73c` before a result is returned. | This locates the actual end-packet decision path for further format and authorization tests. It does not identify an accepted certificate or demonstrate an App signature bypass. Emulator only. |
| A structurally shaped certificate candidate passes the first secure header checks but fails later validation. | The invalid stock-package prefix reaches `0x100cc6ac` and fails its MCUboot magic/header test. `tools/probe_certificate_route.py` also sends a synthetic 2,048-byte buffer with magic `0x96f3b83d`, a 32-byte header, and zero image size. Its finalizer trace passes the magic, header-size, and `<=0x800` size branches at `0x100cc704..0x100cc714`, then calls `0x100bd290` at `0x100bb122`. That call returns zero, taking the failure path at `0x100bb172`. | The next gate is inside or below `0x100bd290`; matching the outer header shape does not authorize the input. The synthetic bytes are not a valid certificate and were used only on disposable emulator flash. No unsigned App was installed. |
| A synthetic certificate image reaches the signature verifier and is rejected. | `tools/probe_certificate_route.py` extends the 32-byte synthetic MCUboot header with a matching SHA-256 TLV, a stock SmartPad key-hash TLV, and the stock SmartPad signature TLV. The new header's digest matches (`0x100bdcc4`), then secure code calls verifier `0x100be010` from `0x100bdbc4`. The guest `devcert` end packet still returns `IN` after 2,048 bytes, with the OS and SmartPad headers intact. | This proves the route parses an MCUboot-style image and reaches cryptographic signature validation. Reusing a signature for a different image does not authorize it. No development certificate or unsigned App was accepted; emulator only. |
| An unchanged signed stock App cannot serve as a development certificate. | `tools/probe_signed_app_certificate.py` sends the 1,548-byte stock SmartPad image through `hh01/upd/devcert` on disposable flash. The secure parser reaches `0x100cc70c` with header length `r1=0x40`, while the pinned instruction at `0x100cc70a` compares against `0x20`. The complete request returns `IN`; its bytes remain in secure slot `0x10080800`, but a fresh cold boot still reaches stock Home with zero resets. OS and SmartPad image headers are unchanged. | A correctly signed stock App has the wrong header shape for this certificate route and fails before its App signature can establish any authorization. Retention of rejected bytes is not certificate acceptance. This does not rule out a valid 32-byte-header certificate or a different vulnerability. Emulator only. |
| A rejected development-certificate image remains in its flash slot but does not prevent the tested cold boot. | After the synthetic signed-shape candidate returns `IN`, the disposable emulator flash contains its exact 2,048 bytes at slot offset `0x80800` (secure alias `0x10080800`), where the provisioned baseline was erased. `tools/probe_certificate_route.py` checks those bytes, then boots a copy from flash without saved RAM. It reaches the stock Home screenshot with zero guest resets. | The route writes this candidate before or despite final rejection. A normal Home boot with the invalid slot does not show that the certificate was accepted or trusted. This behavior is emulator-only; no rejected certificate payload should be sent to hardware based on this probe. |
| Persisted rejected `devcert` bytes do not authorize the tested modified App image. | On a disposable copy retaining the rejected synthetic certificate in slot `0x10080800`, `tools/probe_certificate_route.py` changes one SmartPad payload byte and recomputes its SHA-256 TLV. The next cold boot reaches the BSP validation breakpoint `0x00105e4a` with secure return status 4, the same App rejection status seen without that certificate candidate. The certificate slot bytes remain unchanged. | This checks one invalid certificate and one modified App image on OS 7.1.0.4421. It directly rules out treating the persisted rejected bytes as an App-signature bypass in that case; it does not rule out a valid certificate or a different vulnerability. Emulator only. |
| The four certificate update resources store rejected images in distinct secure slots without granting the tested App authorization. | `tools/probe_certificate_variants.py` sent the same 2,048-byte invalid signed-shape image (SHA-256 `b7d509e7...54e8bd`) through guest `devcert`, `dbgcert`, `revcert`, and `testcert` on separate disposable emulator flash copies. Each returned `IN` and retained the exact submitted bytes at flash offsets `0x80800`, `0x80000`, `0x81000`, and `0x82000`, respectively. Each copy cold-booted to stock Home with zero resets and intact OS/SmartPad headers. After changing one SmartPad payload byte and recomputing its digest, the secure boot result was App status 4 on all four copies; the submitted certificate bytes remained in their slots. Evidence: ignored `.build/certificate-variants-_i43_k03/summary.json`. | The route name selects a secure flash slot, but writing this rejected image does not authorize the modified App in the tested case. This is one invalid image and one modified App, not a test of a valid certificate or a general proof about the certificate mechanism. Do not send these inputs to hardware. |
| A dynamically counted hub survives deletion of an older Archive program, but not subsequent compaction. | On the three-program disposable emulator fixture, a guest USB deletion of `USERNEXT` changed only status byte `0x00ffff68`. The old fixed-count EvoHub booted into repeated guest resets. The new optional `EVO_DYNAMIC_ARCHIVE_COUNT` hook counts active headers above itself on each boot; `tools/validate_multi_app_installer.py --stock-smartpad-child` cold-booted with zero resets after the deletion, registered the hub, and reproduced EvoColor and relocated SmartPad child screens. Evidence: ignored `.build/multi-app-validator-5ar_z_6f/summary.json`. A separate guest Catalog `GarbageCollect` trial after deletion moved the hook upward by 360 bytes and erased its old address; the emulator requested four resets and did not reach Done. Evidence: ignored `.build/hub-gc-probe/`. | The dynamic count fixes one stale-iterator count in the emulator. It does not make absolute hook, launcher, or callback addresses relocation safe. Do not use this hub on hardware or compact Archive while it is installed. The physical single-App SmartPad has not been tested with deletion above its records. |
| Directly dispatching relocated EasyData from a SmartPad/EasyData hub fails to open EasyData. | A 102,400-byte holder with signature-free hub, relocated SmartPad, and relocated EasyData was staged in 15 guest Python writes on disposable emulator flash. `validate_segmented_app_installer.py` confirmed exact writes, signed-image preservation, cold boot, and `Reset RAM`. `probe_stock_duo_hub_limit.py` then opened SmartPad, reached EasyData's relocated callback, and found the hub screen unchanged. The hub's first launch event began `02 00 0a 20`, but the saved event passed to EasyData began `02 01 00 00`. Evidence: ignored `.build/stock-duo-candidate/manifest.json`, `.build/segmented-app-validator-5a8tfbbb/summary.json`, and `.build/stock-duo-hub-limit-c9nluq55/summary.json`. | This is an emulator failure boundary, not a working two-App installer. A later nonzero event overwrites the hub's saved launch event. Exploratory changes to preserve that event did not produce a validated EasyData launch. The established EvoColor/SmartPad hub code was restored. No hardware write was attempted. |
| The OS launcher can independently open two signature-free relocated Apps after secure boot. | `build_segmented_app_installer.py --stock-smartpad-easydata-tiles` staged a 102,400-byte holder in 15 guest Python writes on disposable emulator flash. The new hook assigned relocated EasyData to free slot 0 and relocated SmartPad to slot 8, leaving signed image bytes intact. `validate_segmented_app_installer.py` passed exact stage writes, interrupted-stage refusals, cold boot, and guest `Reset RAM`. `validate_stock_dual_tiles.py` then checked launcher slots 0 and 8, both unsigned image hashes and absent signature TLVs, both relocated callbacks, SmartPad's opening screen and `Y=` quit/reopen, EasyData's no-sensor menu, the original signed EasyData tile, and both Apps again after a second guest `Reset RAM`. Evidence: ignored `.build/stock-dual-tiles-candidate/manifest.json`, `.build/segmented-app-validator-wtriehjr/summary.json`, and `.build/stock-dual-tiles-lsthgl2t/summary.json`. | This is two OS-launched App tiles in the emulator, not acceptance by the secure verifier or OS updater. Slot 8's signed SmartPad launcher pointer is replaced in RAM, although the signed image remains intact. The physical calculator still has only the separately installed SmartPad copy. EasyData sensor activity, arbitrary Archive layouts, GarbageCollect, and hardware operation of this two-tile variant remain unverified. |
| A second two-tile hook can be staged below the existing SmartPad hook in the synthetic post-install layout. | `build_segmented_app_installer.py --stacked-existing-smartpad --chunk-size 4096` produced 27 stages for `ARCHIVE 42 0 12 16529216`. `probe_stacked_dual_tiles.py` guest-installed every stage on the corrected-SmartPad fixture, checked exact write ranges and unchanged older Archive and signed bytes, and opened the older SmartPad after stage 0 and the new holder header. The final cold boot registered EasyData in slot 0 and relocated SmartPad in slot 8; both opened before and after guest `Reset RAM`. Evidence: ignored `.build/stacked-dual-tiles-unique/manifest.json` and `.build/stacked-dual-tiles-t8xgs7ul/summary.json`. | The fixture has synthetic older records, not a full physical Archive copy. The new records need distinct data and tokenized header names (`DUOIMG`, `BOOTDUOA`); duplicate names stopped iteration before the new hook. An 8,192-byte first guest stage faulted, while 4,096-byte stages passed. No physical migration, sensor check, or compaction recovery has been validated. |
| An original source-built unsigned App can coexist with the existing unsigned SmartPad in the synthetic post-install layout. | `build_segmented_app_installer.py --stacked-original-with-smartpad` generated a 4,096-byte EvoColor holder and unique Archive names. `probe_stacked_original_app.py` completed three guest Python writes, opened the older SmartPad after the new holder header but before the final hook, and checked unchanged older Archive and signed bytes. The final cold boot assigned EvoColor to slot 0 and the older unsigned SmartPad record to slot 8. EvoColor opened, responded to Up, quit with `Y=`, and reopened; both Apps opened after two guest `Reset RAM` cycles. Evidence: ignored `.build/stacked-original-candidate/manifest.json` and `.build/stacked-original-app-x5fj4knn/summary.json`. | This is original App creation through a post-boot launcher hook on synthetic emulator flash. The physical Archive has no complete backup or fresh free-span check, and the candidate has not been installed on hardware. It does not make the secure verifier or OS updater accept unsigned images and does not survive Archive compaction. |
| The original unsigned EvoColor App opened on the owner's calculator after RAM reset. | The owner exported ten visible Archive user records; physical read-only header and data hashes matched those exports and the two installed SmartPad records. A 4,096-byte first-stage attempt reset RAM and left no holder bytes. Two guarded 1,024-byte stages, a 44-byte holder header, and a 556-byte boot record then each printed `NATIVE 42`; `ArchiveLayout.py` returned `ARCHIVE 42 0 14 16524520`. After OS `Reset RAM`, the owner saw EvoColor's blue screen, `Up` changed it to red/yellow, and `Y=` returned Home. The regular SmartPad tile opened, exited, and reopened. `APPSTATE.py` read physical launcher pointers `16525312` (EvoColor) and `16530008` (unsigned SmartPad), source count 17, and relocated VTOR `538181632`. Both Apps reopened after a second OS `Reset RAM` and an ordinary power off/on. A final physical `EVHAA` export matched all ten saved user variables and four App payloads. A matching compact emulator trial passed two Reset RAM cycles. Evidence: [hardware log](HARDWARE.md) and ignored `.build/stacked-original-app-g8bzh95o/summary.json`. | This is owner-reported physical execution of original code from a signature-free Archive image across two RAM resets and a power cycle, with physical launcher pointer and data-hash readback. Full feature behavior and compaction durability are still unverified. The installed image was registered after secure boot; the OS updater and verifier were not shown to accept it. |

The read-only `ArchiveInventory.py` diagnostic now reports each Archive
header's address, data length, type, status, name tokens, and fingerprint. It
stores numeric header metadata in one temporary RAM list, `EVIAB`, for WebTILP
export. `validate_archive_inventory.py` checked the exported list against all
twelve records in the synthetic post-SmartPad emulator fixture and confirmed
that signed images and Archive flash were unchanged. The fixture's first ten
records are synthetic 24 KB programs, so their sizes do not describe the
physical calculator. The physical inventory and record-data backup remain
outstanding. Evidence: ignored `.build/archive-inventory-qe08zjaq/summary.json`.

### App variables after both temporary type-gate patches

[`probe_second_app_gate.py`](../tools/probe_second_app_gate.py) used the local
`evo-jailbreak` sender to patch two OS instructions only in disposable emulator
memory after boot. The first patch makes the general Archive eligibility check
pass. The second replaces the type-18 rejection branch at `0x004e06e6` with a
NOP; the sender verifies and restores both original instruction bytes before
saving flash. Without patches, and with only the first patch, a signed stock
SmartPad App candidate returned `CN` and left Archive unchanged. With both,
guest `hh01/xfr/var` accepted that candidate and an original EvoColor image
with a matching digest but **no signature TLV**. Each became an exact archived
type-18 record containing the complete App image. A breakpoint on secure
verifier `0x100be010` was not reached during the unsigned transfer.

Both copies cold-booted to stock Home with zero resets. Launcher slot 0 stayed
empty, signed slots 1–8 stayed intact, and neither new variable appeared in
the ordinary variable directory. Evidence: ignored
`.build/two-app-gates-vfu3v94b/summary.json`. This demonstrates an App-shaped
Archive storage route behind two deliberately bypassed type checks; it does
not install or register an OS App. The patches are debugger-only research
controls, not a guest-reachable exploit or hardware result.

### Single-App Archive durability boundary

On a disposable synthetic ten-record layout matching the calculator's reported
`ARCHIVE 42 0 10 16531352` address, changing only the status byte of older
`USER0001` from `0xff` to zero made the corrected fixed-count SmartPad image
request two resets instead of reaching Home. Its screenshot remained at the
Texas Instruments splash. The tested hardware installer itself was unchanged.
The `--dynamic-archive-count` variant of
`tools/validate_hardware_layout_candidate.py` installed relocated SmartPad,
cold-booted after that same status-byte retirement with zero resets, opened
SmartPad with its control screen, and reopened after guest `Reset RAM`. Its
installer SHA-256 was `4bd4a9aba128a599b86a3bbcb9a603153a22a0db276eca660a8cb9efa647b73b`.
Evidence: ignored `.build/smartpad-old-record-probe/` and
`.build/hardware-layout-candidate-wd3qirr1/summary.json`.

The dynamic variant still failed guest Catalog `GarbageCollect` after the
retirement. The OS moved its boot hook upward by `0x6004` bytes, erased the old
hook location, and the emulator requested four resets without reaching Done.
This was a one-byte synthetic retirement, not a guest USB deletion or a physical
calculator test. The owner's installed `SmartPadCandidate10Fixed.py` is still
the fixed-count version; none of these trials changed that device.

[`probe_gc_raw_storage.py`](../tools/probe_gc_raw_storage.py) tested whether
raw bytes outside Archive records could hold a fixed-address trampoline.
After guest deletion of `USERNEXT` on a disposable three-program flash, host
markers at `0xD00000`, `0xE00000`, `0xF00000`, `0xFF0000`, and `0xFFF000` all
survived a cold boot to Home. Guest Catalog `GarbageCollect` reached Done with
zero resets and erased every marker; none remained elsewhere in Archive.
In isolated controls, a marker at each of `0x700000`, `0x900000`, and
`0xB00000` instead cold-booted to the “Install OS & Apps” screen. The signed
image region stayed byte-identical in the clean compaction trial. Evidence:
ignored `.build/gc-raw-storage-tmixqclg/summary.json`. These tested raw
locations do not supply persistent code storage across OS compaction; the
result does not characterize every flash address or the physical device.

A movable boot entry now has a narrower positive emulator result. A 68-byte
stack-copied stub finds the current active BOOTMARK header and passes its
address to a small continuation that recomputes the Archive iterator count.
In `tools/probe_movable_boot_gc.py`, an older synthetic record was retired by
host edit, the guest OS completed GarbageCollect, and BOOTMARK moved from
`0x00fc396c` to `0x00fc9970` without changing its 512 data bytes. A fresh cold
boot reached stock Home with zero resets before and after compaction; signed
images stayed byte-identical. Evidence is in ignored
`.build/movable-boot-gc-f0_pwg09/summary.json`. This isolates code-entry and
iterator relocation. It does not include App registration, relocated image
pointers, a guest-written installer, or physical hardware. The currently
installed SmartPad hook remains fixed-address and must not be compacted.

The newer `GCBOOT` prototype extends this to both unsigned Apps and the
custom icon. `tools/build_gc_boot_record.py` builds a stack-copied Archive
locator, a relocatable boot continuation, a RAM-resident Home/icon refresh,
and a RAM copy of SmartPad with 41 nearby call veneers. The refresh rebases
EvoColor's launcher and icon pointers when Archive moves. In
`tools/probe_gc_boot_app.py`, the host appends this record and retires three
older hooks on a **synthetic** 16-record flash fixture. The guest OS then
deletes one variable and runs GarbageCollect twice. Both compactions finish
with zero resets; all 13 then 12 active Archive headers and payloads, plus
the signed image region, remain byte-identical. The live RAM pointers rebase
after each compaction. Fresh boots after each move register both unsigned
RAM launchers, show the same custom icon pixels, and open EvoColor and
SmartPad. An OS `Reset RAM` after the second compaction also preserves both
App launches and the icon. The latest report is in ignored
`.build/gc-boot-app-wa4i963h/summary.json`. This first result used
host-prepared Archive writes.

`tools/build_gc_upgrade16.py` now emits five guarded Python stages for the
reported 16-record layout. `tools/validate_gc_upgrade16.py` transferred and
ran all five through the emulator, verifying each flash change. The first
three wrote 1,024-byte pieces of GCBOOT, the fourth wrote its 44-byte header,
and the last retired only the three old hook status bytes. A fresh boot with
both old and new hooks active also reached Home. From this **guest-installed**
state, two OS GarbageCollect operations and a later OS Reset RAM preserved
both unsigned App launches, the custom icon, every active Archive payload,
and the signed images. Pressing `On` from each GC Done screen returned to
Home in the same RAM session; the icon and both Apps worked before any reboot.
Evidence: `.build/gc-upgrade16-validator-ootfh09r/summary.json`. Nine negative/resume
trials in `tools/validate_gc_upgrade16_guards.py` refused changed headers,
occupied space, missing data, and a damaged new hook without flash changes;
partial retirement completed the two remaining status bytes. Evidence:
`.build/gc-upgrade16-guards-5djx_77f/summary.json`. The read-only stage
diagnostic distinguished erased, completed, and partial writes across six
fixtures without changing Archive. Evidence:
`.build/gc-stage-status16-di3k5zjj/summary.json`.

Home's icon provider is called when the fifth row is built, but not when
focus moves. A GCBOOT RAM routine therefore recolors the example icon's
cyan diamond to muted blue while another tile is selected. The routine
checks the Home grid and the original navy corner. An emulator pixel test
found 1,080 diamond pixels changed on focus loss, restored all 1,080 on
focus return, and reproduced EvoColor's opening screen with no Archive or
signed-image changes. Evidence:
`.build/gc-hover-icon-xerqaqyj/summary.json`. This is still synthetic
emulator evidence. The owner's calculator has not received GCBOOT or run
GarbageCollect; its installed hooks remain fixed-address.

The current focused validators are `tools/validate_exploit.py`,
`tools/validate_boot_boundary.py`, `tools/trace_boot_validation.py`,
`tools/validate_archive_boot.py`, `tools/probe_app_transfer.py`,
`tools/probe_update_package.py`, `tools/probe_single_app_update.py`,
`tools/probe_update_policy.py`,
`tools/probe_certificate_route.py`,
`tools/probe_certificate_variants.py`,
`tools/probe_gc_raw_storage.py`,
`tools/probe_second_app_gate.py`,
`tools/probe_home_ui_registration.py`,
`tools/validate_guest_vector.py`, `tools/validate_guest_home_tile.py`,
`tools/build_unsigned_app_image.py`, `tools/validate_unsigned_archive_app.py`,
`tools/validate_archive_wrap.py`, `tools/validate_archive_forge.py`,
`tools/validate_archived_relaunch.py`, and `tools/validate_boot_persistence.py`.
They use the sibling `ti84evo-emu` checkout
and leave reports under ignored `.build/` directories.

These are separate barriers. Automatic native execution after repeated fresh
boots is verified in the emulator through the forged Archive stack copy. The
owner's calculator also registered and launched relocated SmartPad after a
real `Reset RAM`; the first Home hook lost its tile on App exit. The corrected
hook reopened it after `Y=` quit in a later owner-reported trial. The guest installs
the unsigned image in Archive and registers its App record after secure boot.
This does not make the OS updater accept unsigned Apps. An unsigned EasyData
copy now reaches its no-sensor menu in the emulator. The OS-managed App
installation route and the caller of “This application is not properly signed
to run on this calculator” still need investigation.


## SDK runner and icon-state emulator milestone

The optional `GcSdk16` runner extends the garbage-collection-safe boot hook.
It scans active Archive records for CRC-checked `EVOP/1` carriers, runs the
newest valid one, handles App key events and exit, and falls back to EvoColor
when no carrier remains. A C header, graphics examples, an Archive-read
example, timer and sprite examples, project template, container builder,
WebTILP carrier, and emulator launch helper are in `sdk/` and `tools/`. The
Archive-read example displayed its success color before and after compaction;
the timer example confirmed a live counter. A fixed-RAM linked mode now
resolves read-only C strings and sprite data while rejecting mutable globals.
The runner found a carrier below a guest-transferred 143 KiB Archive variable
(`.build/evop-emulate-4wg6k074/`), skipped a corrupted newer carrier in favor
of an older valid one (`.build/evop-corrupt-hyyfk8p3/`), and a negative program
return went Home without resetting. This is a single
shared App tile and a version-1 image without runtime relocations, not an
OS-managed App installation route. RAM variable access and writes were not
available at this stage.

The guarded six-stage runner was reinstalled through guest USB and its
lifecycle test completed two guest GarbageCollect cycles. After each, the
EVOP program opened in the live RAM session and after cold boot. Active
Archive headers/payloads and signed images were preserved. The second
compaction also retained the selected/idle icon change and the Apps list
opened without a reset. Evidence: `.build/gc-sdk16-vgddcjuw/summary.json`,
`.build/gc-hover-icon-bh5tvdyr/summary.json`, and
`.build/apps-menu-regression-i3zru7kx/summary.json`. This remains emulator
evidence; the owner's calculator still has the earlier fixed-address hooks.

A self-contained 3×5 text helper was added to the EVOP header. The linked
`text_panel.c` carrier launched through the guest-installed runner; its
emulator screenshot and sampled pixels verified two text lines, color, and
edge clipping (`.build/evop-emulate-ncfpxfkr/summary.json`). It does not use
an OS font or change the runner image.
The read-only Archive helper now decodes digit and underscore name tokens.
Guest USB transfers of `TEST1` and `TEST_2` were read by a linked EVOP
example on the guest-installed runner; its screen showed success in
`.build/evop-emulate-5bhhgtnd/summary.json`. The payload includes an eight-byte
Archive prefix, so program code must parse the following type-specific body.
An additional bounded read API now reports the OS type and reads a slice of a
variable without requiring a buffer as large as the complete record. The
`archive_stream.c` example read `APPIMG` through a four-byte buffer, checked
EOF and invalid arguments, and drew green on the v4 guest-installed runner
before and after guest GarbageCollect. The older complete-copy helper still
worked on the compacted image. Evidence:
`.build/evop-emulate-nirc0nzb/`, `.build/evop-emulate-iywtp1pa/`, and
`.build/evop-emulate-u05yd7do/`. RAM variable access and writes were still
unavailable at this stage; this did not establish a general OS variable service.
An EVOP Archive enumeration helper now returns active, ASCII-representable
record names, OS type IDs, and raw lengths. An emulator program found active
`APPIMG`, `MULTIAPP`, and `GCFIXC` while skipping retired `GCFIXD`; it drew
green before and after guest GarbageCollect. Evidence:
`.build/evop-emulate-hjib0i14/` and `.build/evop-emulate-hy10svpk/`.
A separate stock OS probe transferred `LOADMOD` to RAM and found two matching
heap copies of its source and encoded name. A pointer table at `0x2017d128`
and `0x2017d12c` referenced the second copy in that saved state. Entering
Python triggered memory movement; the observed reads came from heap-management
code, not a verified variable lookup service. Evidence:
`.build/evop-ram-var-probe-6u9f_tms/`. The runner still leaves `read_var` and
`write_var` null; these addresses are not a stable SDK API.
An OS-table follow-up found the active object-table bounds through a pinned
firmware pointer, rather than using either stale heap copy. In a saved stock
state the table held archived `EVMOD`; after a RAM `LOADMOD` transfer it held
`LOADMOD`; after Python imported the module it held both, at moved heap
addresses (`tools/analyze_ram_variable_table.py`). The three saved table
inspections are under `.build/evop-ram-var-probe-6u9f_tms/table-*.json`.
A guest EVOP program then
used a bounded, read-only table lookup for a RAM type-15 Python source. It
drew red with no RAM script and green after `LOADMOD` was transferred, while
rejecting an archived script, a missing or lowercase name, and a too-small
destination. Signed images stayed unchanged (`tools/probe_evop_ram_read.py`,
`.build/evop-ram-read-800pm5gx/`). The SDK exposes this narrow lookup as
`evo_ram_python_source`; it is not a general OS variable service and has no
hardware validation.
A stock-emulator Python `store_list('EVLST',[11,22,33])` control exposed an
active OS list object with metadata kind `0x611`, format `0x602`, and a
type-specific body containing 11 expression tokens. The OS's USB export of
that RAM list transferred into a separate disposable guest runner without
running Python in that runner. Its EVOP probe drew red before transfer and
green afterward, checked the exact token stream and element count, refused an
undersized destination without modifying it, and rejected archived, missing,
and invalid-name controls. Signed images stayed unchanged. Evidence:
`tools/probe_ram_list_layout.py`, `.build/ram-list-layout-xuzc_6o0/`,
`tools/probe_evop_ram_list.py`, `.build/evop-ram-list-w2kdy9sp/`. This adds
`evo_ram_list_tokens`, a bounded read-only helper pinned to OS 7.1.0.4421.
It does not decode numeric values, write variables, or establish hardware
behavior; the general `read_var`/`write_var` callbacks remain unavailable.
A stock `store_list('EVLST',[11,22,33])` write trace showed the OS first
inserting a temporary heap object into its live table at `0x00387644`. The
list name/type setup at `0x0038ce28` later wrote the low and high bytes of
`0x611`; a subsequent heap move at `0x0044a16e` copied that metadata to its
final location. The apparent final write was therefore relocation, not a
callable list-creation service. The stock caller entered name setup through
`0x0044ba50` with an encoded name and a live object-table slot. A disposable
EVOP trial called that higher-level routine with the same argument shapes,
but the guest reset before name setup returned. Signed images stayed
unchanged. Evidence: `tools/probe_ram_list_store_trace.py`,
`tools/probe_ram_list_source_trace.py`,
`.build/ram-list-store-trace-n00t3zii/`,
`tools/probe_evop_ram_store.py`, `.build/evop-ram-store-kv_h0rmd/`.
The direct old-slot call is rejected as an SDK write route; it did not use the
later OS-owned temporary allocation and bounded helper.
The opt-in `evo_ram_create_small_int_list` helper now creates 1–8 element,
0–999 integer RAM lists with five-letter uppercase names on pinned OS
7.1.0.4421 emulator fixtures. A program that creates its list on Up and
returns `EVO_PROGRAM_EXIT` in that same callback returned Home, relaunched,
received Up and `Y=`, and returned Home again. Independent tests exercised
two- and three-element lists, stock-matching native USB exports, guest
GarbageCollect, and recreation after OS Reset RAM. Continuing after assignment
retained a stale key event in an older control. Evidence:
`tools/validate_evop_ram_list_unbroken.py`,
`tools/validate_evop_ram_create_gc_reset.py`,
[RAM lifecycle](EVOP_RAM_LIFECYCLE.md), and ignored
`.build/evop-ram-unbroken-3_ubhppw/summary.json` and
`.build/evop-ram-create-gc-reset-hqnrmngw/summary.json`.
The general `write_var` callback remains null; other variable types and
calculator hardware have not been tested.
An EVOP program then tested the lower-level Archive write service on a
disposable v4 runner image (`tools/probe_evop_archive_write.py`,
`.build/evop-archive-write-7vk_iagb/`). It scanned the active header chain,
required an erased 512-byte span, and wrote one guarded four-byte marker.
The first launch changed exactly `0x00fbd4b0..0x00fbd4b3` in Archive; the
program returned green with no guest reset. After a fresh emulator boot it
returned green again, with the marker and all Archive and signed App bytes
unchanged. Other flash regions changed during cold boot, so a whole-image
equality check would be too strict. This establishes a narrow persistent
write primitive in the emulator, not a valid Archive record or SDK save API.
The next disposable EVOP trial used that primitive to append an exact 48-byte
type-15 Python data payload and 44-byte Archive header for `EVSAVE`. It wrote
data, header tail, then magic, checked the active record after launch, and
reopened it without rewriting Archive after a cold boot. OS GarbageCollect
moved its header from `0x00fbd1c8` to `0x00fbe1f4` while preserving the payload
and all earlier active payloads. The runner still opened after a post-GC cold
boot, and the OS USB directory listed `EVSAVE type=15 archived=true`.
Signed App images stayed unchanged. Evidence: `tools/probe_evop_archive_record.py`,
`.build/evop-archive-record-9dbxqrt1/`. This is a fixed, disposable emulator
record; it does not yet accept arbitrary program data, update an existing
record, or provide a hardware-tested save API.
An opt-in linked module now accepts a caller-supplied uppercase name and
bounded CRLF Python source, builds the record on the calculator, and appends
it through the same guarded order. One EVOP program appended `EVSAVA` and
`EVSAVB`, then rejected a conflicting name, a lowercase name, and malformed
line endings. The two exact records were listed by the OS, survived a cold
retry with no Archive rewrite, moved through OS GarbageCollect with all prior
active payloads preserved, and reopened after a post-GC cold boot. Signed App
images stayed unchanged. Evidence: `sdk/evo_archive_write.c`,
`tools/validate_evop_archive_append.py`, `.build/evop-archive-api-n_mjqro1/`.
This remains emulator-only and append-only; mutable saves and a general
`write_var` callback are still unimplemented.
Host-prepared partial-record controls then exercised the append helper's
recovery checks on disposable emulator flash. Four exact data/header prefixes
completed as active `EVSAVA` and `EVSAVB` records. An out-of-order header
tail, an occupied data byte, a non-prefix data word, and an occupied header
byte were refused with no guest Archive write. Signed images stayed
unchanged. Evidence: `tools/validate_evop_archive_resume.py`,
`.build/evop-archive-resume-8xvsz16q/`. These are staged flash snapshots,
not a power cut during the flash service call.
The experimental library now has a two-name replacement operation. Its
validator staged both exact records, cold-booted and ran OS GarbageCollect
with both still active, then called the replacement operation to retire the
older record. That changed only the old status byte after the move. A cold
retry made no Archive change; a second GarbageCollect removed the retired
record and left the new version in the OS directory. Signed App images and
all other active payloads remained unchanged. Evidence:
`sdk/evo_archive_replace.c`, `tools/validate_evop_archive_replace.py`,
`.build/evop-archive-replace-0pzf80v9/`. The control pauses between complete
record operations, not during a flash word program. Hardware behavior and a
general mutable-save format are still open.
The SDK now links multiple project source files with `--linked`. A two-source
example called `palette_next()` from a separate translation unit and retained
its mutable state across callbacks on the v4 guest runner. It reset on relaunch.
Guest GarbageCollect preserved the carrier, all 20 active records, and signed
images; the program reopened after compaction. Evidence:
`.build/evop-multifile-8ixyrtpo/` and
`.build/resident-gc-final-gc-05j3dxzy/`. This is emulator evidence only.
The `evo_sdk.py emulate` project command also sent and launched a generated
`DEMOAPP` carrier and stopped at its RAM entry when asked; evidence is under
`.build/evop-emulate-t6160m1n/` and `.build/evop-emulate-gjb77upi/`.

The custom cyan-diamond tile now uses different colors for selected and idle
Home states in synthetic emulator tests. The RAM recoloring routine also
accepted a second selected/idle PNG pair with green and magenta accents in a
host-patched emulator fixture. The builder checks that one accent changes
reversibly and the corner remains fixed. Independent shape changes and a
general two-asset Home redraw path remain future work. The icon-authoring
guide is `docs/ICONS.md`. Earlier EvoColor-bearing fixtures clear RAM when the
Apps memory-management list opens. A secure-fault trace isolated a null
App-information callback in EvoColor's launcher. The revised `GcSdk16`
candidate supplies a 196-byte RAM descriptor and the guest-installed emulator
fixture now opens the Apps list with EvoColor visible and no reset
(`.build/apps-menu-regression-d_5qp2oi/summary.json`). The same menu also
opened after guest GarbageCollect (`.build/apps-menu-regression-e1ptd272/summary.json`). Hardware still has the
older launcher and has not tested this fix.
Selecting EvoColor then produced the same variable/Archive error screen as
selecting signed SmartPad in the stock emulator menu; neither selection reset
the guest (`.build/apps-menu-trace/select.png` and `stock-select.png`).

No SDK runner, hover routine, or GarbageCollect migration has been validated
on the owner's calculator yet.

The ten saved WebTILP user-variable exports now reconstruct the first ten
Archive records through guest USB in disposable emulator flash. The resulting
first twelve header fingerprints and all sixteen payload hashes match the
owner's read-only inventory and data-hash reports. Adding the six validated
exploit records then installing `GcSdk16` through guest Python produced two
successful guest GarbageCollect cycles. The second followed guest USB deletion
of `Image1`, which changed only the expected Archive status byte. A separately transferred EVOP program
opened in the same RAM session and after cold boot following both cycles.
The Apps management list did not reset, and the selected/idle icon retained its
1,080-pixel color difference after the second compaction. Guest USB removal of
the program then restored EvoColor. This is stronger
layout coverage than the earlier synthetic-user fixture, but it is still an
emulator reconstruction, not a physical flash dump or hardware compaction.
See `.build/physical-export-fixture/summary.json`,
`.build/gc-sdk16-w3qiu6_2/summary.json`, and
`.build/gc-physical-exports-gx9zzx0m/summary.json`.

## Next experiments

Validate the revised Apps-list callback on hardware after the guarded
`GcSdk16` installation and Archive preflight. The older six emulator controls
still reproduce the null-pointer fault; the new candidate opens the list.
Other Memory Management actions, including deleting an App, remain untested.

Investigate a stable Home redraw path for independently authored idle and
selected assets with different shapes. The current path accepts two PNGs but
only one reversible accent-color change. Extend the icon-authoring guide with
the broader format after an emulator implementation and hardware check.

1. Identify an App installation path outside the ordinary variable transfer,
   or a guest-reachable way to pass both of its App exclusions without
   compromising boot. External type 11 maps to internal type 18 and fails the
   Archive eligibility check; a debugger-only bypass then reaches an explicit
   App exclusion before image validation. The package update path accepts the
   complete stock bundle but not a single signed stock App or a modified
   SmartPad image; tested policy values do not alter this boundary. TI's
   [Connect Evo guide](https://education.ti.com/en/product-resources/eguides/eguide-84-evo/evo-connect-user-guide.html)
   describes reinstalling the OS as transferring the OS and apps together.
   Test whether the native exploit can reach persistent state that affects the
   verifier's authentication decision.
2. Repeat the physical reset and Home-exit check across more sessions. The
   corrected-hook trial reopened SmartPad after two `Reset RAM` operations and retained
   it after ordinary off/on, but repeated resets and longer-term durability
   remain open.
3. Test additional Archive layouts with the iterator continuation. The two
   tested cycles for SmartPad do not prove full durability. Give the tile an
   independent icon, then pursue an
   OS-managed App installation route and trace verifier decisions that the
   ordinary transfer and updater paths do not expose, including what the
   certificate resources validate.
4. Keep emulator and physical evidence separate. The owner's calculator has
   launched unsigned relocated SmartPad after two `Reset RAM` operations and reopened the
   corrected tile after `Y=` quit; the emulator supplies instruction and flash
   checks, while hardware results are owner-reported screens.
5. Extend the unsigned EasyData emulator trial beyond its no-sensor menu.
   Test more App paths and a real sensor when available. Completed stages can
   now be rerun, and an exact word-aligned prefix can be resumed in the
   emulator; handle partly programmed words before a
   physical EasyData write.

The earlier FlowEVO and shell experiments remain available at
`archive/pre-exploit-only-2026-12-26` without occupying the active exploit tree.

The SDK linked-image path now places initialized and zero-filled writable C
globals inside the EVOP load image. The unchanged runner copies that image on
each tile launch. In the emulator, `stateful_counter.c` kept state across two
Up-key callbacks (cyan, red, green) and reset to cyan after exit and relaunch.
The builder rejects allocatable sections left outside the image and verifies
its BSS bytes are zero. Evidence:
`.build/evop-stateful-bx544x46/summary.json` and
`.build/evop-linker-zb4364uf/summary.json`. This does not add RAM variable
services or establish hardware ABI stability.
The linked builder now adds weak freestanding `memcpy`, `memmove`, `memset`,
`memcmp`, and `strlen` implementations. A guest EVOP program used all five,
including both directions of an overlapping move, drew green, and returned
Home. Signed images stayed unchanged. Evidence:
`tools/validate_evop_runtime.py`, `.build/evop-runtime-92k1wl37/`. This is
emulator-only support for those functions, not a general C library or heap.

An `EVOMENU` carrier gives the GCBOOT runner a shared-tile
program picker. The menu scans active Archive carriers, lets Down select and
Up open a program, and transfers control through a RAM trampoline. Two
independently transferred programs opened and returned Home before and after
guest GarbageCollect; active payloads and signed images were preserved. A
corrupt selected carrier was refused, then a valid one opened after
retransferring the menu last. Evidence:
`.build/evop-menu-_vr_d0lq/summary.json`. The newer runner source prefers a
valid `EVOMENU` record even after a later program transfer. The disposable
runner check passed the same launch, GarbageCollect, and corrupt-carrier
checks with a later carrier present; evidence:
`.build/evop-menu-97nxyxw9/summary.json`. The rebuilt v4 guarded package
also passed all 41 guest stages, GCFIXC module transfer, and this menu check
on its completed image (`.build/evop-menu-zpsc91kr/summary.json`). Hardware
behavior remains unverified.

The EVOP lifecycle now has a same-name guest USB replacement control. An
archived `LIFETST` carrier opened the blue example; a second transfer under
that name retired the first record, kept one active carrier, and opened the
green replacement. Guest USB deletion retired the remaining record, changed
one Archive status byte, and restored the EvoColor fallback. A separate guest
GarbageCollect removed the retired record, preserved the active replacement,
and still opened green (`.build/evop-lifecycle-yi0c_5uv/` and
`.build/resident-gc-final-gc-bwul7tzg/`). The desktop `evo_sdk.py update` and
`remove` commands export and validate an existing EVOP carrier before writing
or deleting; fake USB controls passed (`tools/validate_evop_lifecycle_usb.py`).
These are emulator and fake-device results, not physical update/remove proof.
This is emulator evidence only and does not establish a separate Home tile for
each EVOP program.

The first physical GCBOOT test booted after Reset RAM and opened the Apps list
without a RAM clear. The selected custom icon was stable cyan, but the owner
reported that its unselected state mostly stayed cyan and flickered muted blue.
The emulator's selected/idle screenshots do not prove stable physical hover
behavior. The redraw timing needs investigation before claiming that part of
the icon goal complete.

The owner then ran one physical OS `GarbageCollect` with USB unplugged. It
finished and returned Home; EvoColor and regular SmartPad both opened in the
same RAM session. Opening `Mem Management/Delete... > Apps` after that GC
cleared RAM. Both Apps still opened after the automatic RAM clear. The earlier
pre-GC Apps-list success and emulator cold-boot post-GC test missed this
live-session failure. The owner supplied a short video that shows the icon
steady cyan while selected and still cyan in sampled frames after TI-BASIC is
selected, consistent with the reported intermittent muted-blue flashes.
Post-GC Apps-list repair and stable idle color remain open hardware blockers.

An emulator trial reproduced the post-GC Apps-list reset from the same live
RAM session. The refresh copied the relocated App launcher over callback 4,
replacing the RAM information callback with a flash pointer; the 204-byte RAM
descriptor itself was unchanged. Restoring callback 4 after relocation made
the live list open without a reset after two guest GC cycles. The icon video
prompted a separate trace: Home redraws from its landscape drawing buffer,
so recoloring only the displayed portrait framebuffer produced cyan/blue
flicker. The revised hook copies the icon to RAM, switches its palette with
focus, and recolors the landscape source buffer. Nine 100–500 ms post-GC
idle samples were muted blue in the emulator. Evidence:
`.build/gc-physical-exports-j6qlijao/first-app-ram.json`,
`.build/gc-physical-exports-y6e6w8g5/summary.json`, and
`.build/gc-live-hover-91f6r90t/summary.json`.

The physical Archive after the owner's GC and Apps-list RAM clear reported
`ARCHIVE 42 0 14 16517352`. A seven-stage `GCFIXA` replacement was built
for that exact post-GC layout and guest-installed on a reconstruction from
the saved user exports. The four data stages, old-hook retirement,
header-tail stage, and four-byte header activation all ran without a guest
reset. Both interim states booted normally. The final build opened EvoColor,
regular SmartPad, and the Apps list; two more guest GC cycles preserved active
records and signed images and opened the Apps list from the live post-GC RAM
session. Six stale-layout or out-of-order stage controls refused without
changing flash. Evidence: `.build/gc-fix14-38k7kp0y/summary.json`,
`.build/gc-physical-exports-xm52m6fu/summary.json`, and
`.build/gc-fix14-guards-bu5r7bd8/summary.json`. The replacement is packaged
at `deliver/GcFix14/`; its physical installation requires a matching old
record fingerprint and one-stage-at-a-time validation. See [GCFIX14.md](GCFIX14.md).

The physical full-span probe matched `ARCHIVE 42 0 14 16517352`, but the
read-only relocated old-record fingerprint was `GCOLD 42 0xc531fdea`, against
the emulator reconstruction's `0xbc55a030`. This contradicts the exact-byte
premise of `GcFix14`; its stages must not run. The mismatch may be in the
4,096-byte data or the 44-byte Archive header. A smaller read-only probe is
being used to distinguish those cases before revising the migration. On
physical hardware `GcFixBase14.py` returned data/header fingerprints
`0x287823ea` and `0x47ced16d`; the emulator reconstruction returned
`0x352395f6` and `0x666d743f`. A separate emulator-tested read-only
`GcFixHeader14.py` now checks the header identity before any new installer
work. Its emulator trial made no guest reset or signed-image/Archive change.
The physical `GCIDENT` began `0xe7833001`, not the `2TE#` Archive magic, so
the old GCBOOT is at another address. `GcFind14.py` now scans the bounded
Archive header chain for active GCBOOT without writing flash; the emulator
control found its reconstructed header and preserved Archive. The physical
scan located active GCBOOT at `0x00fc1b34`, 544 bytes above the reconstruction.
Moving one 544-byte record below GCBOOT in the emulator copy reproduces the
six hardware code words and the old-address 44-byte FNV, but not the old-address
4,096-byte FNV; this remains a layout hypothesis. A guarded read-only probe
`GcActual14.py` now fingerprints the actual GCBOOT address. Physical hardware
and the emulator reordered-order control both printed
`GCACTUAL 42 0x352395f6 0x666d743f`; the wrong-order control refused. This
confirms the active GCBOOT bytes at their physical address, while the lower
AppVar data remains different from the reconstructed fixture. A read-only
`GcMap14.py` checks the surrounding headers. Every old-order `GF` installer
remains stopped.
The physical `GcMap14.py` run cleared RAM before printing; both Apps remained
visible afterward. Emulator no-reset evidence for that probe did not predict
its hardware behavior. It is stopped, and the adjacent header map remains
unknown on hardware.
The revised physical-order GCFIXA installer avoids comparing the lower AppVar
data against the exported fixture. In guest-emulator trials, all seven stages
installed, preserved that record even with a modified data byte, and survived
GarbageCollect with both Apps and the Apps list functioning. Nine post-GC idle
icon samples stayed muted blue. The package is in `deliver/GcFixPhysical14/`;
Hardware `PF0` returned `NATIVE 42`; the old GCBOOT data/header fingerprint
still matched afterward. The owner reported missing App tiles around an
accidental off/on. The remaining physical stages are held while the current
Home state is checked. A separate emulator cold boot after PF0 still had Home
and the EvoColor launcher pointer `0x20140600`.
The physical `APPSTATE.py` still found both RAM launcher pointers and RAM
VTOR after PF0, but read Home source count `15` instead of the earlier `17`;
both App tiles were absent. Exiting Python then cleared RAM. An emulator cold
boot plus the same probe after PF0 had count `17`, so the hardware UI state
is not reproduced by that fixture. The physical Python exit then cleared RAM
and both Apps reappeared; the emulator quit confirmation exited without a
reset. This is a runtime-state anomaly with an unknown cause, distinct from
the confirmed PF0 flash write.
Physical PF1 and PF2 each returned `NATIVE 42`; PF3 cleared RAM before a
result, while both Apps still worked.
The physical `Pf3Status14.py` result was `PFTHREE 42 0 255`; the fourth
block was erased and the old hook active. A single guarded PF3 retry then
returned `NATIVE 42`. Physical PFR, PFT, and PFH then each returned
`NATIVE 42`, and the read-only postflight returned
`GCFIX 42 OK 0x13123db4 0 255`. `ArchiveLayout.py` then returned
`ARCHIVE 42 5 12 16522036`, matching the final emulator fixture exactly:
the diagnostic stops at the retired old GCBOOT and cannot enumerate the
active new record below it. The earlier status-0 expected line was wrong.
The owner also reported a RAM clear while quitting Python; current App
behavior after that clear is pending.

An archived-module orchestrator is a future installation path: modules could
hold bounded stages while one launcher verifies each readback and stops on a
failed guard. Archive module transfers change the current fixed-address
layout, and the native Python loader's object layout can vary with program
shape, so this needs emulator work before replacing the staged trial.
Deliberate RAM exhaustion is not a reliable installation checkpoint; it can
interrupt a flash write and does not automatically resume the Python launcher.
The active one-click installation target uses archived bounded stages, automatic
readback gates, and a deliberate OS Reset RAM handoff through an Archive
checkpoint and ASM boot hook. See [ONE_CLICK_INSTALLER.md](ONE_CLICK_INSTALLER.md).
An emulator stock control showed the `RAM Cleared` screen with zero guest
system resets. On the installed-hook fixture, the same menu sequence entered
the secure exception handler and requested a reboot. A stock watchpoint
located the actual RAM zeroing call chain at `0x00380740` → `0x0038089c` →
`0x0044c460` → `0x003b7234` → `0x00453c30`; its observed range was
`0x200f21e8` through `0x2017dc00`.

An emulator-only ASM call from Python to the traced deferred status writer at
`0x00118724` with status `12` cleared the temporary Python program in a stock
fixture. Enter returned to stock Home without a CPU reset; a native-return
control left the program intact. Archive and signed images were unchanged.
The current installed-hook and `GCFIXA` fixtures instead entered the same
secure-exception reboot path seen after their menu Reset RAM. This is not yet
a hardware-ready one-click handoff. See [ONE_CLICK_INSTALLER.md](ONE_CLICK_INSTALLER.md).
The installed menu path's secure UART report showed HardFault with stacked
`PC = 0` after clearing the RAM vector table. Restoring VTOR to flash before
the deferred request changed the failure to SecureFault at the stack-copied
GCBOOT entry `0x2009abb8`; VTOR was verified as `0x00100400` before clearing.
The hook needs a clean post-clear handoff beyond a VTOR restoration.

An Apps-list deletion control on disposable post-GC emulator flash opened
matching `DELETE ...?` prompts for EvoColor and stock SmartPad. Confirming
EvoColor removed it from the live Apps list without a guest reset or any
Archive or signed-image byte change. A fresh cold boot registered its Home
tile again (`tools/probe_app_list_delete.py`,
`.build/app-list-delete-m2tu8390/`). OS Apps-list deletion is therefore not
a persistent uninstall path for this Archive-backed launcher. The SDK's
carrier removal uses a separate archived-variable deletion with a backup;
the Apps-list deletion result has not been tried on hardware.

The experimental EVOP SDK runner's first execution slot at `0x20170040`
overlapped the resident recovery routine at `0x20171000`. A no-write linked
program with a 3,108-byte load image exited normally, while a 4,708-byte
image reset the disposable guest on `Y=` (`tools/probe_evop_size_collision.py`,
`.build/evop-size-collision-h8d332ch/`). A host-patched resident fixture with
the runner and linked image moved to `0x20173000` exited both sizes without
reset (`.build/evop-size-collision-6igd257q/`). A bounded two-slot save
example then wrote, read, survived cold boot and two guest GarbageCollect
passes, settled a staged two-active interruption, and updated again
(`tools/validate_evop_save.py`, `.build/evop-save-rnhtr1kc/`). These are emulator
results from a host-patched fixture. The staged upgrade is described below.

The measured post-GarbageCollect 4 KiB GCFIXB fixture was used to build a
guarded 41-stage GCFIXD v5 package with the EVOP runner at `0x20173000`.
All stages completed through guest USB/Python, the installed record matched
the package, Home and the Apps list opened, and signed images stayed unchanged
(`.build/guest-resident-upgrade-3u2nfau0/`). Four invalid-layout controls
refused without flash writes (`.build/guest-resident-guards-xisztla_/`). The
read-only progress probe distinguished ten stage boundaries, and the compact
postflight distinguished installed, preinstall, and damaged records.
The grouped follow-up installed GCFIXC after five guest Archive transfers;
the five archived USB wrappers reproduced that result. On the final GCFIXC
fixture, two saved-byte updates, two GarbageCollect passes, cold boots, and
the OS directory check passed (`.build/evop-save-222nogqh/`). A local 56-file
v5 ZIP is reproducible and rejected a damaged stage ZIP and altered screen
reference (`tools/validate_evo_sdk_release.py`). All are emulator or offline
results; hardware v5 installation remains untested.

On the final post-GarbageCollect emulator fixture, the custom EvoColor icon
changed from cyan when selected to blue when idle (1,080 changed icon pixels),
then returned to cyan on reselection. The idle pixel stayed blue across 15
live RAM samples from 10 through 500 ms, with no guest resets
(`.build/gc-hover-icon-e5s6yxcr/`, `.build/gc-live-hover-jzrivnmt/`).
The final GCFIXC fixture also passed an OS Reset RAM check with EvoColor and
SmartPad opening, and a later GarbageCollect check preserved all 19 active
Archive records while Home and the Apps list opened before and after it
(`.build/gc-sdk-reset-iqcdpmhb/`, `.build/resident-gc-final-gc-h93hjir2/`).
These checks do not substitute for a v5 hardware installation test.

An exact 32,768-byte linked EVOP image then ran on that post-GC fixture.
Its final BSS byte started zero, retained a written value on the next
callback, and reset on relaunch. The program exited to Home, launched again
after cold boot and GarbageCollect, and left signed images unchanged. The
builder refused a larger image (`tools/validate_evop_max_image.py`,
`.build/evop-max-image-lzas7rqh/`). This validates the declared image limit
in the emulator; it does not establish hardware performance at that size.

The experimental Archive save library's bounded payload was extended from
96 to 255 bytes without changing its two-slot record format. On the final
installed-hook emulator fixture, a 255-byte save survived cold boot and
GarbageCollect, updated through both slots, and refused a 256-byte input.
The one-byte save, append-only writer, and exact-content replacement
regressions also passed on that fixture, including their GC and directory
checks (`.build/evop-save-max-oowr0mos/`, `.build/evop-save-f1uqoy3u/`,
`.build/evop-archive-api-1byfy7c0/`,
`.build/evop-archive-replace-9ipqsj5u/`). This is emulator evidence only.
Four partial-write prefixes resumed and four occupied or out-of-order
variants refused without Archive changes on the same current runner
(`.build/evop-archive-resume-zcoi4hjt/`).

A guarded emulator-only deferred Reset RAM payload now checks the active
GCFIXC and EVCKPA records by name, length, and full-record FNV before making
the request. On the final post-GC fixture, the request removed its RAM Python
program and caused one guest system reset, then Home, both Apps, and the Apps
list worked. Archive and signed images were unchanged. Altered hook and
checkpoint controls returned `NATIVE 46` and `NATIVE 47` with no reset or
flash write (`tools/validate_resident_reset_request.py`,
`.build/resident-reset-request-h6nnmpw3/`). Boot-time installer continuation
and hardware validation remain open.
