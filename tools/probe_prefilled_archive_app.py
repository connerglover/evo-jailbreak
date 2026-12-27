"""Try the unsigned SmartPad Archive App below preexisting user programs.

All writes occur in disposable emulator flash. This layout is experimental and
does not generate a hardware installer or prove OS-managed App installation.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import tempfile

from audit_launcher_registry import ROOT, audit
from build import compile_payload
from relocate_stock_smartpad import build_image as relocate_smartpad
from validate_archive_wrap import HOME_SHA256, KEYS, run
from validate_unsigned_archive_app import SMARTPAD_OPEN_SHA256, encoded, launcher_pointer


USER_PROGRAMS = (
    ("USERKEEP", b"# USERKEEP ORIGINAL DATA\nx=314159\n"),
    ("USERNEXT", b"# USERNEXT ORIGINAL DATA\n" + b"N" * 253 + b"\n"),
    ("USERTHRD", b"# USERTHRD ORIGINAL DATA\n" + b"T" * 1097 + b"\n"),
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("parent_evidence_dir", type=Path,
                        help="completed validate_boot_persistence.py evidence directory")
    parser.add_argument("--preexisting-count", type=int, choices=(1, 2, 3), default=1)
    parser.add_argument("--bundle", type=Path,
                        default=ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--target", type=Path,
                        default=ROOT.parent / "ti84evo-emu/target/release")
    args = parser.parse_args()
    source, bundle, target = (args.parent_evidence_dir.resolve(), args.bundle.resolve(),
                              args.target.resolve())
    audit(bundle)
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    for binary in (cli, sender):
        if not binary.is_file():
            parser.error(f"missing emulator tool: {binary}")

    output = Path(tempfile.mkdtemp(prefix="prefilled-archive-app-", dir=ROOT / ".build"))
    baseline = output / "baseline.flash"
    run(output / "provision.txt", str(cli), "provision", str(bundle),
        "--flash-file", str(baseline))
    flash = output / "user-programs.flash"
    shutil.copyfile(baseline, flash)
    first_header = 0x00FFFFD4
    next_header = first_header
    user_headers = []
    for name, contents in USER_PROGRAMS[:args.preexisting_count]:
        program = output / f"{name}.py"
        program.write_bytes(contents)
        before = flash.read_bytes()
        run(output / f"{name}-send.txt", str(sender), str(bundle), str(flash),
            str(program), name, str(output / f"{name}.state"), "--archive")
        current = flash.read_bytes()
        if (current[16 + next_header:16 + next_header + 4] != b"2TE#" or
                current.count(contents) != 1 or
                current[16 + next_header + 44:16 + 0x1000000] !=
                before[16 + next_header + 44:16 + 0x1000000]):
            raise RuntimeError(f"guest did not append {name} without changing prior Archive")
        length = struct.unpack_from("<I", current, 16 + next_header + 16)[0]
        if not 48 <= length <= 2048:
            raise RuntimeError(f"unexpected {name} Archive record length: {length}")
        user_headers.append(next_header)
        next_header -= ((length + 3) & ~3) + 44
    user_flash = flash.read_bytes()
    user_region_start = next_header + 44

    holder_source = output / "APPIMG.py"
    holder_source.write_bytes(b"#" + b"A" * 1502 + b"\n")
    holder_flash = output / "holder-source.flash"
    shutil.copyfile(flash, holder_flash)
    run(output / "holder-send.txt", str(sender), str(bundle), str(holder_flash),
        str(holder_source), "APPIMG", str(output / "holder-source.state"), "--archive")
    holder_original = holder_flash.read_bytes()
    holder_header = next_header
    holder_length = struct.unpack_from("<I", holder_original, 16 + holder_header + 16)[0]
    holder_start = holder_header - holder_length
    holder_data = bytearray(holder_original[16 + holder_start:16 + holder_header])
    holder_meta = holder_original[16 + holder_header:16 + holder_header + 44]
    if (holder_length != 1536 or holder_meta[:4] != b"2TE#" or
            holder_data[20:27] != b"APPIMG\0" or
            holder_original[16 + user_region_start:16 + first_header + 44] !=
            user_flash[16 + user_region_start:16 + first_header + 44]):
        raise RuntimeError("guest holder placement or user program changed")

    boot_header = holder_start - 44
    start = boot_header - 512
    title, tick = start + 288, start + 352
    image_vma = holder_start + 128
    record_vma = image_vma + 0x40
    image, manifest = relocate_smartpad(bundle, image_vma)
    callback = int(manifest["callback_vma"], 16) & ~1
    if len(image) > holder_length - 128 or int(manifest["record_vma"], 16) != record_vma:
        raise RuntimeError("relocated SmartPad does not fit the guest holder")
    holder_data[128:128 + len(image)] = image
    holder_record = bytes(holder_data + holder_meta)

    hook, hook_disassembly = compile_payload(
        ROOT / "payload/archive_boot_home_tile.S", output / "hook-build",
        (f"EVO_UNSIGNED_APP_RECORD=0x{record_vma:08x}",
         f"EVO_HOME_TITLE_VMA=0x{title:08x}",
         f"EVO_HOME_TICK_VMA=0x{tick | 1:08x}",
         f"EVO_ARCHIVE_BOOT_HEADER=0x{boot_header:08x}",
         f"EVO_ARCHIVE_RECORDS_ABOVE={args.preexisting_count + 1}",
         "EVO_ARCHIVE_CONTINUE=1"))
    tick_code, tick_disassembly = compile_payload(
        ROOT / "payload/systick_home_tile.S", output / "tick-build")
    (output / "hook-disassembly.txt").write_text(hook_disassembly, encoding="utf-8")
    (output / "tick-disassembly.txt").write_text(tick_disassembly, encoding="utf-8")
    if len(hook) > 176 or len(tick_code) > 160:
        raise RuntimeError("shifted hook or tick code exceeds its record slot")

    parent = (source / "slot0-guest.flash").read_bytes()
    parent_header = 0x00FFFFD4
    old_data = parent[16 + parent_header - 384:16 + parent_header]
    old_meta = bytearray(parent[16 + parent_header:16 + parent_header + 44])
    if len(old_data) != 384 or old_meta[:4] != b"2TE#" or old_data[20:28] != b"BOOTMARK":
        raise RuntimeError("unexpected parent boot record template")
    data = bytearray(b"\xff" * 512)
    data[:112] = old_data[:112]
    struct.pack_into("<I", data, 104, (start + 112) | 1)
    data[112:112 + len(hook)] = hook
    data[288:295] = b"EVOAPP\0"
    data[352:352 + len(tick_code)] = tick_code
    struct.pack_into("<I", old_meta, 16, 512)
    boot_record = bytes(data + old_meta)

    template = (ROOT / "payload/archive_install_unsigned_app.S.in").read_text(encoding="utf-8")
    installer_source = output / "installer.S"
    installer_source.write_text(
        template.replace("@HOLDER_TARGET@", f"0x{holder_start:08x}")
        .replace("@HOLDER_SIZE@", str(len(holder_record)))
        .replace("@HOLDER_BYTES@", encoded(holder_record))
        .replace("@BOOT_TARGET@", f"0x{start:08x}")
        .replace("@BOOT_SIZE@", str(len(boot_record)))
        .replace("@BOOT_BYTES@", encoded(boot_record)), encoding="utf-8")
    program = output / "UNSIGNED.py"
    run(output / "build.txt", "python", str(ROOT / "tools/build.py"),
        str(installer_source), "--output", str(program))
    install_flash = output / "installed.flash"
    shutil.copyfile(flash, install_flash)
    run(output / "send.txt", str(sender), str(bundle), str(install_flash),
        str(program), "UNSIGNED", str(output / "sent.state"))
    installed = run(output / "install.txt", str(cli), "run", str(bundle),
                    "--flash-file", str(install_flash), "--load-state", str(output / "sent.state"),
                    "--keys", KEYS, "--max-cycles", "650000000")
    current = install_flash.read_bytes()
    if ("resets: 0" not in installed or
            current[16 + holder_start:16 + holder_header + 44] != holder_record or
            current[16 + start:16 + holder_start] != boot_record or
            current[16 + user_region_start:16 + first_header + 44] !=
            user_flash[16 + user_region_start:16 + first_header + 44] or
            current[16 + 0x380000:16 + 0x680000] !=
            user_flash[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("guest installation failed or damaged a protected region")

    cold_flash = output / "cold.flash"
    shutil.copyfile(install_flash, cold_flash)
    cold_state = output / "cold.state"
    screen = output / "cold.png"
    cold = run(output / "cold.txt", str(cli), "run", str(bundle),
               "--flash-file", str(cold_flash), "--max-cycles", "700000000",
               "--save-state", str(cold_state), "--screenshot", str(screen))
    if ("resets: 0" not in cold or
            hashlib.sha256(screen.read_bytes()).hexdigest() != HOME_SHA256):
        raise RuntimeError("shifted boot record did not return to Home")
    pointer = launcher_pointer(cli, bundle, cold_flash, cold_state)
    if pointer != record_vma:
        raise RuntimeError(f"shifted App record was not registered: {pointer:#x}")

    listing_flash = output / "directory.flash"
    shutil.copyfile(cold_flash, listing_flash)
    directory = run(output / "directory.txt", str(sender), str(bundle),
                    str(listing_flash), str(output / "directory.cbor"),
                    "UNUSED", str(output / "directory.state"), "--app-directory")
    for name in [program[0] for program in USER_PROGRAMS[:args.preexisting_count]] + ["APPIMG"]:
        if directory.splitlines().count(f"{name} type=15 archived=true") != 1:
            raise RuntimeError(f"{name} missing from directory after installation")

    open_flash = output / "open.flash"
    shutil.copyfile(cold_flash, open_flash)
    open_screen = output / "open.png"
    opened = run(output / "open.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(open_flash), "--load-state", str(cold_state),
                 "--keys", "down down down down enter wait=300",
                 "--max-cycles", "300000000", "--screenshot", str(open_screen))
    if ("resets: 0" not in opened or
            hashlib.sha256(open_screen.read_bytes()).hexdigest() != SMARTPAD_OPEN_SHA256):
        raise RuntimeError("shifted relocated SmartPad did not show its expected opening screen")

    below = output / "AFTERAPP.py"
    below.write_bytes(b"# AFTERAPP\n" + b"P" * 2990 + b"\n")
    pressure_flash = output / "pressure.flash"
    shutil.copyfile(cold_flash, pressure_flash)
    run(output / "pressure-send.txt", str(sender), str(bundle), str(pressure_flash),
        str(below), "AFTERAPP", str(output / "pressure-sent.state"), "--archive")
    pressure_bytes = pressure_flash.read_bytes()
    if (pressure_bytes[16 + start:16 + first_header + 44] !=
            current[16 + start:16 + first_header + 44] or
            pressure_bytes[16 + 0x380000:16 + 0x680000] !=
            current[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("lower Archive allocation damaged an existing record or signed image")
    pressure_cold = output / "pressure-cold.flash"
    shutil.copyfile(pressure_flash, pressure_cold)
    pressure_state = output / "pressure-cold.state"
    pressure_screen = output / "pressure-cold.png"
    pressure_boot = run(output / "pressure-cold.txt", str(cli), "run", str(bundle),
                        "--flash-file", str(pressure_cold), "--max-cycles", "700000000",
                        "--save-state", str(pressure_state), "--screenshot", str(pressure_screen))
    if ("resets: 0" not in pressure_boot or
            hashlib.sha256(pressure_screen.read_bytes()).hexdigest() != HOME_SHA256 or
            launcher_pointer(cli, bundle, pressure_cold, pressure_state) != record_vma):
        raise RuntimeError("shifted App did not register after a lower Archive allocation")
    pressure_directory_flash = output / "pressure-directory.flash"
    shutil.copyfile(pressure_cold, pressure_directory_flash)
    pressure_directory = run(output / "pressure-directory.txt", str(sender), str(bundle),
                             str(pressure_directory_flash),
                             str(output / "pressure-directory.cbor"), "UNUSED",
                             str(output / "pressure-directory.state"), "--app-directory")
    for name in [program[0] for program in USER_PROGRAMS[:args.preexisting_count]] + [
            "APPIMG", "AFTERAPP"]:
        if pressure_directory.splitlines().count(f"{name} type=15 archived=true") != 1:
            raise RuntimeError(f"{name} missing after a lower Archive allocation")

    reset_flash = output / "reset.flash"
    shutil.copyfile(pressure_cold, reset_flash)
    reset_state = output / "reset.state"
    reset_screen = output / "reset.png"
    reset = run(output / "reset.txt", str(cli), "run", str(bundle),
                "--flash-file", str(reset_flash), "--load-state", str(pressure_state),
                "--keys", "2nd toggle wait=300 7 wait=300 1 wait=300 2 wait=1000",
                "--max-cycles", "800000000", "--save-state", str(reset_state),
                "--screenshot", str(reset_screen))
    if ("resets: 1 " not in reset or
            hashlib.sha256(reset_screen.read_bytes()).hexdigest() !=
            "bb283e691c89714d4daf16a01ebadd25ddbdd8e7eb6f3bbf847ffbe1d6a4db30" or
            reset_flash.read_bytes()[16 + 0x680000:16 + 0x1000000] !=
            pressure_cold.read_bytes()[16 + 0x680000:16 + 0x1000000] or
            reset_flash.read_bytes()[16 + 0x380000:16 + 0x680000] !=
            pressure_cold.read_bytes()[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("shifted App or user variables failed after guest Reset RAM")
    reset_home_state = output / "reset-home.state"
    reset_home_screen = output / "reset-home.png"
    reset_home = run(output / "reset-home.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(reset_flash), "--load-state", str(reset_state),
                     "--keys", "enter wait=300", "--max-cycles", "300000000",
                     "--save-state", str(reset_home_state),
                     "--screenshot", str(reset_home_screen))
    if ("resets: 1 " not in reset_home or
            hashlib.sha256(reset_home_screen.read_bytes()).hexdigest() != HOME_SHA256 or
            launcher_pointer(cli, bundle, reset_flash, reset_home_state) != record_vma):
        raise RuntimeError("shifted App did not register after dismissing RAM Cleared")
    reset_directory_flash = output / "reset-directory.flash"
    shutil.copyfile(reset_flash, reset_directory_flash)
    reset_directory = run(output / "reset-directory.txt", str(sender), str(bundle),
                          str(reset_directory_flash),
                          str(output / "reset-directory.cbor"), "UNUSED",
                          str(output / "reset-directory.state"), "--app-directory")
    for name in [program[0] for program in USER_PROGRAMS[:args.preexisting_count]] + [
            "APPIMG", "AFTERAPP"]:
        if reset_directory.splitlines().count(f"{name} type=15 archived=true") != 1:
            raise RuntimeError(f"{name} missing from directory after guest Reset RAM")
    reset_open_flash = output / "reset-open.flash"
    shutil.copyfile(reset_flash, reset_open_flash)
    reset_open_screen = output / "reset-open.png"
    reset_open = run(output / "reset-open.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(reset_open_flash), "--load-state", str(reset_home_state),
                     "--keys", "down down down down enter wait=300",
                     "--max-cycles", "300000000", "--screenshot", str(reset_open_screen))
    if ("resets: 1 " not in reset_open or
            hashlib.sha256(reset_open_screen.read_bytes()).hexdigest() != SMARTPAD_OPEN_SHA256):
        raise RuntimeError("shifted SmartPad failed to open after guest Reset RAM")

    result = {"preexisting_archive_programs":
              [program[0] for program in USER_PROGRAMS[:args.preexisting_count]],
              "preexisting_header_vmas": [f"0x{header:08x}" for header in user_headers],
              "shifted_holder_header_vma": f"0x{holder_header:08x}",
              "shifted_boot_header_vma": f"0x{boot_header:08x}",
              "smartpad_callback_vma": f"0x{callback:08x}",
              "user_program_listed_after_boot": True,
              "unsigned_app_registered_after_boot": True,
              "lower_archive_allocation_listed_after_boot": True,
              "guest_reset_ram_preserved_archive_and_app": True,
              "smartpad_open_sha256": SMARTPAD_OPEN_SHA256,
              "evidence_dir": str(output),
              "scope": f"{args.preexisting_count} preexisting and one later Archive program on disposable emulator flash only"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
