# Detailed research reference

This preserves the README's detailed research and validator commands as of 2026-12-28. For current capabilities, see [README](../README.md) and [research status](RESEARCH.md).

---

<div align="center">

  # TI-84 Evo exploit research

  <b>Native-code entry exploit research for TI-84 Evo OS 7.1.0.4421, with a minimal payload and tools for studying persistence and unsigned OS apps.</b>

  <p>
    <img src="https://img.shields.io/badge/target-TI--84%20Evo%20OS%207.1.0.4421-b45309?style=flat-square" alt="TI-84 Evo OS 7.1.0.4421" />
    <img src="https://img.shields.io/badge/kind-security%20research-b45309?style=flat-square" alt="Security research" />
    <img src="https://img.shields.io/badge/mostly-emulator%20evidence-b45309?style=flat-square" alt="Mostly emulator evidence" />
  </p>

</div>

> [!NOTE]
> This is exploit research on the author's own calculator. Most results are **emulator-only**;
> reliability on physical hardware is largely untested, and each claim below states exactly what has
> and has not been verified. No TI firmware is distributed here — the OS bundle is kept locally under
> ignored `info/`. The previous app shells and FlowEVO port are preserved in Git history at tag
> `archive/pre-exploit-only-2026-12-26`.

## 🎯 Current capability

[`deliver/NATIVE.py`](../deliver/NATIVE.py) enters native Thumb code from the
calculator's Python app. The owner reported `NATIVE 42` on a physical calculator
running OS 7.1.0.4421. The [guest instruction trace](../evidence/answer-trace.txt)
records the same result in the emulator. This is volatile code execution in the
nonsecure context. An emulator test now confirms the loader can be kept in
Archive, restored to RAM through Memory Management after a fresh boot, and
rerun without another host transfer. A separate guest-installed Archive record
now executes a Thumb trampoline automatically after fresh emulator boots and
returns to Home. Its error-unwind route does not require predicting the stack
guard. An independent unsigned App image now launches from Archive after the
boot hook registers it in the emulator. On the owner's OS 7.1.0.4421
calculator, a layout-specific signature-free SmartPad copy was written to
Archive, registered after `Reset RAM`, and opened from its added `EVOAPP` tile.
The first hook lost its tile after exit. The corrected hook was then installed
on the calculator, and the owner reported that the tile opened SmartPad after
two `Reset RAM` operations, remained available after `Y=` quit, and opened a
second time.
An ordinary power off/on with USB unplugged also retained the tile and launch.
These are owner-reported visual results; OS-managed installation remains open.
An original unsigned [EvoColor](../payload/evo_color_app.c) was subsequently staged
in Archive below the SmartPad records on the physical calculator. After one OS
`Reset RAM`, the owner saw its blue screen with a cerulean plus; `Up` changed
it to red with a yellow plus, and `Y=` returned Home. The regular SmartPad tile
also opened, exited, and reopened. The new hook uses the one extra Home tile
for EvoColor and redirects the existing SmartPad launcher to the unsigned
Archive copy. A read-only hardware probe confirmed both Archive pointers and
the active RAM vector table. Both Apps reopened after a second OS `Reset RAM`
and an ordinary power off/on. The OS updater and secure signature verifier did not
install or approve either unsigned image.
A final read-only hardware hash check matched all ten saved user Archive
variables and both SmartPad and EvoColor record payloads after installation.

The [exploit description](EXPLOIT.md) explains the entry path and its
layout check. [Research status](RESEARCH.md) records the verified boot and
app boundaries and the next experiments.
An emulator-only native probe also wrote four marker bytes to a chosen Archive
address through an oversized-record length wrap. The marker survived cold boot,
but no code ran from it. The probe has not been tested on hardware.
Another emulator-only probe forged an archived Python record through both the
wrapped service and a simpler direct Archive flash writer call. It appeared in
the variable directory after cold boot; its presence does not establish
automatic execution. The direct writer refused a tested address outside Archive.
The boot-persistence validator uses that direct writer to forge a longer record.
Boot copies its controlled bytes onto the variable constructor's stack, reaches
Thumb code in Archive at `0x00ffffb4`, and resumes the stock Home screen. A
second fresh boot reaches the same code. This is emulator evidence for automatic
post-reset execution, not a physical-device result.
The same validator also installs a larger Archive record whose boot code restores
a SmartPad Home-slot callback after reset. Opening SmartPad executes unsigned
Archive code and visibly draws over its screen. This reuses an existing tile;
installing a separate genuine unsigned App is still open.
The [guest Home tile validator](../tools/validate_guest_home_tile.py) now installs a
seventeenth tile through an Archive-backed SysTick handler. It appears after
each of two fresh emulator boots and launches unsigned Archive code from its
own Home position. The callback draws its own screen without SmartPad code,
and the tile has its own `EVOAPP` title. Its icon still comes from SmartPad.
That tile validator alone does not install an independent App image.

The [unsigned Archive App validator](../tools/validate_unsigned_archive_app.py)
builds an independent MCUboot-shaped native image with a launcher record and
SHA-256 TLV, but no signature TLV. A guest native installer writes it to
an Archive holder and the persistent boot hook registers its record as App index 0.
Two fresh emulator boots reach the image's own callback and screen. The OS and
stock App image bytes stay unchanged. This route runs after secure boot; it
does not install the image through the OS updater or change the signature
verifier. The holder appears in the guest variable directory. After the hook
restores the Archive iterator, a 9 KB archived program appears in the directory
and the image still launches after another fresh boot. A second archived program
also remains listed after another fresh boot. The iterator restoration uses
OS-specific RAM addresses; the reported ten-record physical layout has now
launched SmartPad after `Reset RAM`, but other layouts remain unverified.

With `--stock-smartpad`, the validator instead copies SmartPad code from the
locally supplied OS bundle into a 1,124-byte unsigned Archive image. The
[relocator](../tools/relocate_stock_smartpad.py) rebases its 39 OS calls, two tail
jumps, and four internal pointers. Guest installation, two fresh boots, and an
Archive callback breakpoint succeed; opening the extra tile matches the stock
SmartPad opening screen byte for byte. This exercises actual SmartPad App code
from Archive, while the original signed SmartPad remains in firmware. The
`Y=` Quit action also returns to the same Home screen as stock SmartPad. The
image is registered after secure boot and is not installed by the OS updater.

The image builder also accepts original C or Thumb source, a name, and an App
ID. [EvoColor](../payload/evo_color_app.c) is a small original example: launch
draws blue, Up redraws red, and `Y=` exits to Home. The validator's
`--native-source` and `--native-name` options guest-install it through the same
Archive hook in the emulator. Its generated `UNSIGNED.py` installer is saved
in the printed evidence directory. This path currently registers one extra
App after boot and uses the tested OS 7.1.0.4421 addresses.
The validator can export the original-code
[`EvoColorCandidate.py`](../deliver/EvoColorCandidate.py) after all emulator
checks pass. Its guest installer refuses occupied Archive targets and a
mismatched OS fingerprint before writing. Physical installation is unverified.

An experimental [Archive App hub](../tools/build_multi_app_installer.py) embeds
two complete unsigned images, EvoColor and EvoTwo, behind the one free launcher
slot. In the emulator, Up and Down from its single `EvoHub` tile reach the
respective child callbacks, both children quit with `Y=`, and both reopen after
guest `Reset RAM`. Stock App slots and the EasyData menu remain intact. The
children are called by the hub; they do not have separate OS launcher slots or
Home tiles. With `--stock-smartpad-child`, the Down child is relocated
signature-free SmartPad instead of EvoTwo; its opening screen, `Y=` quit, and
reopen after `Reset RAM` also passed in the emulator. An ordinary Python program
still runs. This hub has not been tested on hardware.
The hub's boot hook now tolerates guest deletion of an older archived program
in the emulator. Guest `GarbageCollect` after that deletion moves the live
hook and causes resets in the tested layout; do not use this hub on hardware.

A separate [two-tile emulator trial](../tools/validate_stock_dual_tiles.py)
launches relocated, signature-free SmartPad and EasyData through OS launcher
slots 8 and 0. Both opened after two guest `Reset RAM` cycles; EasyData reached
its no-sensor menu, and SmartPad quit and reopened. Signed firmware and older
Archive programs were preserved. The hook replaces SmartPad's launcher pointer
in RAM, and this variant has not been run on the physical calculator.

The [stacked migration probe](../tools/probe_stacked_dual_tiles.py) starts with a
synthetic copy of the corrected twelve-record SmartPad layout. It stages a
second holder below the existing hook in 27 guest Python writes, preserving
the old hook and all older records. The old SmartPad still opens after the
first data write and after the new holder header. The final boot record gives
the new holder and hook distinct Archive names, allowing both unsigned Apps
to open after cold boot and guest `Reset RAM`. This is emulator-only evidence;
the physical Archive contents have not been fully backed up, so the candidate
has not been transferred to the calculator.

An [original-App migration trial](../tools/probe_stacked_original_app.py) adds
source-built EvoColor below that SmartPad hook. The initial 4,096-byte data
write crashed the physical calculator before retaining any Archive bytes. A
compact version wrote the holder through two 1,024-byte data stages, then its
header and boot record. Both Apps opened after two physical `Reset RAM` cycles
and an ordinary power cycle; a read-only hash export matched the saved user
records and all four App payloads. The synthetic emulator trial also covered
both Apps, `Up`, `Y=`, and two Reset RAM cycles.

The [Archive mutation validator](../tools/validate_archive_mutations.py) also
replaces and deletes ordinary archived programs, runs the calculator's
`GarbageCollect` command, and cold-boots again. Both EvoColor and the relocated
SmartPad still launch with their expected opening screens after the tested
compaction cycle in the emulator. Other Archive layouts and physical hardware
remain unverified.
The [repeat-compaction validator](../tools/validate_repeat_compaction.py) confirms
that relocated SmartPad also opens after a second guest `GarbageCollect` cycle.
The [RAM-reset menu validator](../tools/validate_ram_reset_menu.py) selects the
calculator's `Reset` → `All RAM` → `Yes` command in the emulator. The OS reports
`RAM Cleared`, then the unsigned SmartPad App registers and opens again.
The [prefilled Archive probe](../tools/probe_prefilled_archive_app.py) builds a
shifted hook below one to three existing archived programs. Those programs and
one later archived program remain listed after boot and `Reset RAM` in the emulator.
[`ArchiveLayout.py`](../deliver/ArchiveLayout.py) is a read-only native diagnostic
that prints the physical Archive header count, the next header address, and
whether the full 2,136-byte candidate installation range is erased. It has
emulator evidence for zero to three preexisting programs. On hardware it
reported `ARCHIVE 42 0 10 16531352`; a larger read-only variant confirmed its
full 98,904-byte staged candidate span was erased.
The [layout-specific installer builder](../tools/build_layout_app_installer.py)
accepts that `ARCHIVE 42 0 count address` line and builds an unsigned EvoColor
App installer, or a relocated SmartPad installer using the locally supplied
OS bundle. The installer rechecks the Archive chain before writing. Emulator
trials with one to three existing programs launch EvoColor after `Reset RAM`;
the three-program SmartPad trial also launches. A changed layout returns
`NATIVE 46` without writing Archive. A synthetic ten-record emulator layout
matched the hardware address before the SmartPad hardware trial; OS updater
installation remains unverified.
The corrected Home title hook also keeps the calculator's Python app usable:
an emulator trial transfers and runs `print(123)` after EvoColor installation,
then cold-boots and opens EvoColor again. Python also runs after guest `Reset RAM`.
The current hook registers one added App. A second layout-derived installer
returns `NATIVE 46` before writing flash
when it finds the existing App records.
For original native source, the builder also accepts `--holder-size 4096` and
grows the MCUboot body when the compiled callback exceeds 1 KB. A 3,328-byte
image launched and survived `Reset RAM` in the emulator. The pinned EasyData
image needs 97,664 bytes through its hash TLV, so its unsigned copy uses the
staged path.
The staged builder now installs a 98,304-byte Archive holder by splitting its
write into small Python programs. A dense 97,792-byte original EvoColor body
launched after cold boot and guest `Reset RAM` in the emulator. This validates
the size and staging mechanism. An experimental relocated copy of stock
EasyData also opens to its “NO SENSOR” screen and reaches the matching menu
before and after `Reset RAM` in the emulator. Sensor interaction and hardware
execution of EasyData remain unverified. The EasyData relocator uses Capstone 5
(`python -m pip install -r requirements-relocation.txt`).
The staged installer accepts an exact rerun of a completed data stage without
writing flash. In the emulator, it also resumes from an exact four-byte-aligned
prefix when the rest is erased. A partly programmed word returns `NATIVE 45`
without changing flash; recovering that case remains open. After a write, the
loader reads the full payload back before reporting `NATIVE 42`.
If the diagnostic reports status 5 after a deleted archived program, the
[GarbageCollect recovery validator](../tools/validate_layout_gc_recovery.py)
demonstrates the guest's Catalog `GarbageCollect` command before installation.
In the tested emulator layout it removes the retired header, retains two live
programs, and yields a status-0 layout for an EvoColor installer. EvoColor
opens after a cold boot and `Reset RAM`. This is one tested recovery case;
physical calculator behavior remains unverified.

## 🔨 Build the minimal program

With Python 3 and Arm GNU Toolchain (`arm-none-eabi-gcc`, `readelf`, `nm`,
`objcopy`, and `objdump`) on `PATH`:

```powershell
python tools/build.py payload/answer.c --output deliver/NATIVE.py
```

Send `deliver/NATIVE.py` to **RAM** with TI Connect Evo, open the Python app,
and run **NATIVE**. `LAYOUT MISMATCH` means the expected allocation overlap was
not observed and the native call was skipped. The expected output for this OS
build is `NATIVE 42`.

The Rust binary in [`src/main.rs`](../src/main.rs) sends a Python program to the
emulator's guest USB transport; it is not installed on the calculator. It
depends on the sibling `../ti84evo-emu` checkout. The TI firmware bundle is
kept locally under ignored `info/os-archives/` and is not distributed here.

```powershell
python tools/audit_launcher_registry.py
```

That read-only audit requires the local OS bundle and checks the exact app
records, launcher bounds, and unsigned-app error string in the tested firmware.

## 🧪 Recheck in the emulator

Build `evo-cli` in the sibling emulator, then this crate into the same target
directory and run the focused validators:

```powershell
cargo build --release -p evo-cli --manifest-path ../ti84evo-emu/Cargo.toml
$env:CARGO_TARGET_DIR = (Resolve-Path ../ti84evo-emu/target).Path
cargo build --release
python tools/validate_exploit.py
python tools/validate_boot_boundary.py
python tools/trace_boot_validation.py
python tools/validate_archive_boot.py
python tools/probe_app_transfer.py
cargo build --release
python tools/probe_second_app_gate.py
python tools/probe_update_package.py
python tools/probe_single_app_update.py
python tools/trace_app_update_gate.py
python tools/probe_update_policy.py
python tools/probe_certificate_route.py
python tools/probe_certificate_variants.py <certificate_route_evidence_dir>
python tools/probe_signed_app_certificate.py
python tools/validate_boot_persistence.py
# Then pass its printed evidence_dir to:
python tools/probe_home_ui_registration.py <evidence_dir>
python tools/probe_systick_chain.py <evidence_dir>
python tools/validate_guest_vector.py <evidence_dir>
python tools/validate_guest_home_tile.py <evidence_dir>
python tools/validate_unsigned_archive_app.py <evidence_dir>
python tools/validate_unsigned_archive_app.py <evidence_dir> --stock-smartpad
python tools/validate_unsigned_archive_app.py <evidence_dir> --native-source payload/evo_color_app.c --native-name EvoColor --installer-output deliver/EvoColorCandidate.py
python tools/validate_archive_mutations.py <unsigned_app_evidence_dir>
python tools/validate_repeat_compaction.py <archive_mutations_evidence_dir>
python tools/validate_ram_reset_menu.py <repeat_compaction_evidence_dir>
python tools/probe_prefilled_archive_app.py <boot_persistence_evidence_dir>
python tools/probe_prefilled_archive_app.py <boot_persistence_evidence_dir> --preexisting-count 3
python tools/build_archive_layout_probe.py
python tools/validate_archive_layout_probe.py
python tools/build_layout_app_installer.py --layout "ARCHIVE 42 0 3 16775496" --output .build/EvoColorForLayout.py
python tools/validate_hardware_layout_candidate.py --dynamic-archive-count
python tools/probe_gc_raw_storage.py <three_program_prefilled_evidence_dir>
python tools/validate_layout_app_installer.py <prefilled_archive_evidence_dir>
python tools/validate_layout_app_installer.py <prefilled_archive_evidence_dir> --large-probe
python tools/build_segmented_app_installer.py --layout "ARCHIVE 42 0 3 16775496" --holder-size 98304 --min-body-size 97548 --pad-byte 0xa5 --output-dir .build/segmented-easydata-size-dense
python tools/validate_segmented_app_installer.py .build/segmented-easydata-size-dense/manifest.json <three_program_prefilled_evidence_dir>
# Failing research case: EasyData's callback runs, but its UI does not open.
python tools/build_segmented_app_installer.py --layout "ARCHIVE 42 0 3 16775496" --stock-smartpad-easydata-hub --holder-size 102400 --output-dir .build/stock-duo-candidate
python tools/validate_segmented_app_installer.py .build/stock-duo-candidate/manifest.json <three_program_prefilled_evidence_dir> --expected-open-sha256 0b52343abc3c4370373a49e7bafad820ba05d6f6a726eeba3161209a88777b68
python tools/probe_stock_duo_hub_limit.py .build/stock-duo-candidate/manifest.json <segmented_duo_evidence_dir>
# Separate OS launcher tiles for signature-free SmartPad and EasyData; emulator only.
python tools/build_segmented_app_installer.py --layout "ARCHIVE 42 0 3 16775496" --stock-smartpad-easydata-tiles --holder-size 102400 --output-dir .build/stock-dual-tiles-candidate
python tools/validate_segmented_app_installer.py .build/stock-dual-tiles-candidate/manifest.json <three_program_prefilled_evidence_dir> --expected-open-sha256 f6d2235f1689e395171a1ac3ac2e8a2bca867b659fc7d46d4f30da13ee4e7b82 --expected-menu-sha256 005fac456e69ab889da7de43aed7171ad925bdceb2342c8adeb73a97a92bbc38
python tools/validate_stock_dual_tiles.py .build/stock-dual-tiles-candidate/manifest.json <segmented_dual_tiles_evidence_dir> <three_program_prefilled_evidence_dir>
# Migration from the corrected physical SmartPad layout, using a synthetic fixture only.
python tools/build_segmented_app_installer.py --layout "ARCHIVE 42 0 12 16529216" --stock-smartpad-easydata-tiles --stacked-existing-smartpad --holder-size 102400 --chunk-size 4096 --output-dir .build/stacked-dual-tiles-candidate
python tools/probe_stacked_dual_tiles.py .build/stacked-dual-tiles-candidate/manifest.json <smartpad_reinstall_evidence_dir>
# Source-built EvoColor beside the previously installed SmartPad, emulator only.
python tools/build_segmented_app_installer.py --layout "ARCHIVE 42 0 12 16529216" --stacked-original-with-smartpad --holder-size 4096 --chunk-size 4096 --output-dir .build/stacked-original-candidate
python tools/probe_stacked_original_app.py .build/stacked-original-candidate/manifest.json <smartpad_reinstall_evidence_dir>
python tools/validate_archive_inventory.py
# Decode a WebTILP EVIAB export using the count and fingerprint printed by ArchiveInventory.py:
python tools/decode_archive_inventory.py <EVIAB.8xl2> --count 12 --expected-fnv <0x...> --output .build/hardware-archive-inventory.json
python tools/validate_layout_app_installer.py <prefilled_archive_evidence_dir> --stock-smartpad
python tools/validate_archive_wrap.py
python tools/validate_archive_forge.py
python tools/validate_archived_relaunch.py
```

The first validator transfers `NATIVE.py` through guest USB, checks the Thumb
instruction returning 42, then cold-boots from the same flash without saved
RAM. The second changes only disposable emulator flash copies and compares
stock and modified boot screens. Neither test changes the firmware bundle or
tests a physical calculator.
The third stops the BSP immediately after its secure validation call and reads
the returned status for stock, modified OS, and modified SmartPad header and
payload flash. It also recomputes the SHA-256 TLV for a modified SmartPad image
in disposable emulator flash and verifies that the unchanged signature still
causes rejection. It also checks that changing SmartPad's signature TLV type
to an unrecognized value still fails app validation.
The fourth sends a marker Python program to Archive through guest USB, then
cold-boots from its flash without saved RAM. It checks that the source survives
but is not read or executed during the observed boot to Home. This tests one
Archive object and does not establish that other object types cannot auto-run.
The fifth submits a candidate native App file containing the stock SmartPad
image over guest USB. The guest rejects both stock and new-name envelopes. Its
generic variable transfer maps external App type 11 to internal type 18, then
rejects that type before App image installation or signature validation. An
emulator-only debugger patch passes this first check and reaches a second,
explicit App exclusion; the patch is restored before saving flash.
The sixth sends stock and modified OS-and-app packages through the guest update
resource. The modified package is rejected after it erases OS and app regions
in disposable flash, so do not transfer that candidate to hardware.
Add `--trace-secure` to stop at the signature verifier and app failure routine
during two additional modified-package transfers.
The signed single-App update probe compares a complete stock package with
SmartPad alone. The complete package succeeds; an App-only `bundle=0` request
and the tested `/upd/app` URI return `PM`, while `bundle=1` with only SmartPad
returns `IN` after erasing OS and App headers in disposable flash. Do not send
the single-image `bundle=1` candidate to hardware.
The update policy probe checks the `policy` query parameter. With policy `1`,
the modified full package still fails after erasing OS and App headers. Policy
`2` returns `NR` early for both stock and modified packages and leaves those
headers intact. Policy `3` returns `PM` early for the modified package and
also keeps the headers. These trials do not bypass signature validation.
The Archive wrap validator builds three native payloads from source and tests
allocation, an out-of-record Archive write, retirement of a malformed record, and a
rejected write outside Archive. Run these payloads only in the emulator.
The Archive forge validator builds native payloads that copy a guest-created
record through the wrapped write and directly through the lower flash writer.
It checks the record bytes and directory entries after cold boot, then verifies
that the direct writer refuses a tested out-of-Archive target. A type-byte-only
App candidate survives cold boot but is rejected by the guest directory request.
The archived relaunch validator sends `NATIVE.py` to Archive, starts from flash
without saved RAM, restores the program in Memory Management, and checks a new
Thumb trace returning 42. This is manual recovery in the emulator, not boot autorun.
The boot-persistence validator builds a guest installer, writes a forged Archive
record, then boots from its flash without saved RAM. It checks the Archive
instruction trace, a normal Home screen, and execution on another fresh boot.
It then installs a second record through the guest and checks that Home opens
an Archive-resident drawing callback through the existing SmartPad slot.
The generated installer is for disposable emulator flash only.
