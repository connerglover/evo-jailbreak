"""Install an Archive boot trampoline through guest code, then cold-boot it.

Emulator only. This exploits a stack copy and error unwind in OS 7.1.0.4421.
The forged guard deliberately differs from the OS guard. This is not a
hardware-ready installer and does not create an unsigned App.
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
from trace_boot_validation import read_registers
from validate_archive_wrap import HOME_SHA256, KEYS, run


HEADER = 0x00FFFFD4
DATA_LENGTH = 144
DATA_START = HEADER - DATA_LENGTH
COPY_LENGTH = 108
ENTRY_OFFSET = 112
ENTRY = DATA_START + ENTRY_OFFSET
SOURCE_MARKER = b"EVO_FORGED_ARCHIVE_MARKER"
HOOK_DATA_LENGTH = 384
HOOK_DATA_START = HEADER - HOOK_DATA_LENGTH
HOOK_ENTRY = HOOK_DATA_START + ENTRY_OFFSET
APP_CALLBACK = HOOK_DATA_START + 240
APP_KEYS = "down down down right right enter wait=300"
APP_SCREEN_SHA256 = "1187d1ab4aaa7a17fd4ee5ee37f43b82c84ba285119d50b111512c4c4adf0664"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, default=ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--target", type=Path, default=ROOT.parent / "ti84evo-emu/target/release")
    args = parser.parse_args()
    bundle, target = args.bundle.resolve(), args.target.resolve()
    audit(bundle)
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    if not cli.is_file() or not sender.is_file():
        parser.error("build the sibling emulator CLI and this repo's sender first")

    output_root = ROOT / ".build"
    output_root.mkdir(exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix="boot-persistence-", dir=output_root))
    baseline = output / "baseline.flash"
    run(output / "provision.txt", str(cli), "provision", str(bundle),
        "--flash-file", str(baseline))
    original = baseline.read_bytes()
    if original[:8] != b"EVOFLASH" or original[16 + DATA_START:16 + HEADER + 44] != b"\xff" * (DATA_LENGTH + 44):
        raise RuntimeError("Archive target is not erased in provisioned flash")

    # Let the guest OS generate the valid type, name, and source structure.
    source_flash = output / "source.flash"
    shutil.copyfile(baseline, source_flash)
    source = output / "BOOTMARK.py"
    source.write_bytes(b"# " + SOURCE_MARKER + b"\nx=42\n")
    run(output / "source-send.txt", str(sender), str(bundle), str(source_flash),
        str(source), "BOOTMARK", str(output / "source.state"), "--archive")
    stock = source_flash.read_bytes()
    if stock[16 + HEADER:16 + HEADER + 4] != b"2TE#":
        raise RuntimeError("guest-generated Archive header moved")
    original_length = struct.unpack_from("<I", stock, 16 + HEADER + 16)[0]
    original_start = HEADER - ((original_length + 3) & ~3)
    if (original_length != 67 or original_start != 0x00FFFF90
            or struct.unpack_from("<I", stock, 16 + HEADER + 20)[0] != 8
            or struct.unpack_from("<I", stock, 16 + HEADER + 12)[0] != 17):
        raise RuntimeError("unexpected guest Archive record layout")
    data = bytearray(b"\xff" * DATA_LENGTH)
    data[:HEADER - original_start] = stock[16 + original_start:16 + HEADER]
    if SOURCE_MARKER not in data:
        raise RuntimeError("source marker missing")

    trampoline, disassembly = compile_payload(
        ROOT / "payload/archive_boot_error_return.S", output / "return-build")
    (output / "return-disassembly.txt").write_text(disassembly, encoding="utf-8")
    if len(trampoline) > DATA_LENGTH - ENTRY_OFFSET or trampoline[:2] != b"\x55\x21":
        raise RuntimeError("unexpected Archive trampoline")
    # A bad guard takes the constructor's error path. The copy reaches the
    # saved handler pointer at offset 104; saved register values come from a
    # breakpoint on this exact OS image. The trampoline restores that handler.
    for offset, value in (
        (48, 0), (52, 0x0044BD6D), (56, HEADER), (60, 1),
        (64, 0), (68, 0x0038251B), (72, 0x2009ABC8),
        (76, 0x5A5A5A5A), (80, 0x0044BD6D), (84, 0x5A5A5A5A),
        (88, 3), (92, 0x2009ADE0), (96, 0), (100, 0x0060D5A4),
        (104, ENTRY | 1),
    ):
        struct.pack_into("<I", data, offset, value)
    data[ENTRY_OFFSET:ENTRY_OFFSET + len(trampoline)] = trampoline
    header = bytearray(stock[16 + HEADER:16 + HEADER + 44])
    struct.pack_into("<I", header, 16, DATA_LENGTH)
    struct.pack_into("<I", header, 20, COPY_LENGTH)
    record = data + header
    if len(record) != DATA_LENGTH + 44:
        raise AssertionError("bad record length")

    template = (ROOT / "payload/archive_direct_forge.S.in").read_text(encoding="utf-8")
    encoded = "\n".join(
        "    .byte " + ",".join(f"0x{byte:02x}" for byte in record[i:i + 16])
        for i in range(0, len(record), 16))
    asm = (template.replace("@TARGET@", f"0x{DATA_START:08x}")
           .replace("@SIZE@", str(len(record))).replace("@RECORD_BYTES@", encoded))
    if "@TARGET@" in asm or "@SIZE@" in asm or "@RECORD_BYTES@" in asm:
        raise RuntimeError("unfilled installer template")
    installer_source = output / "installer.S"
    installer_source.write_text(asm, encoding="utf-8")
    program = output / "BOOTINST.py"
    run(output / "build.txt", "python", str(ROOT / "tools/build.py"),
        str(installer_source), "--output", str(program))

    flash = output / "guest.flash"
    shutil.copyfile(baseline, flash)
    sent_state = output / "sent.state"
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(program), "BOOTINST", str(sent_state))
    executed = run(output / "install.txt", str(cli), "run", str(bundle),
                   "--flash-file", str(flash), "--load-state", str(sent_state),
                   "--keys", KEYS, "--max-cycles", "650000000")
    if "stop: cycle-limit" not in executed or "resets: 0" not in executed:
        raise RuntimeError("guest installer did not return normally")
    installed = flash.read_bytes()[16 + DATA_START:16 + HEADER + 44]
    if installed != record:
        raise RuntimeError("guest installer did not write the intended record")

    # Each of these boots starts without the saved RAM state.
    breakpoint_flash = output / "break.flash"
    home_flash = output / "home.flash"
    shutil.copyfile(flash, breakpoint_flash)
    shutil.copyfile(flash, home_flash)
    break_state = output / "break.state"
    stopped = run(output / "break.txt", str(cli), "run", str(bundle),
                  "--flash-file", str(breakpoint_flash), "--break", f"{ENTRY + 4:08x}",
                  "--max-cycles", "700000000", "--save-state", str(break_state))
    if f"stop: breakpoint pc=0x{ENTRY + 4:08x}" not in stopped or "resets: 0" not in stopped:
        raise RuntimeError("fresh boot did not execute Archive trampoline")
    registers = read_registers(cli, bundle, breakpoint_flash, break_state, (0, 12, 15))
    if registers[12] != 85 or registers[15] != ENTRY + 4:
        raise RuntimeError(f"unexpected boot trampoline registers: {registers}")
    screenshot = output / "home.png"
    cold = run(output / "home.txt", str(cli), "run", str(bundle),
               "--flash-file", str(home_flash), "--max-cycles", "700000000",
               "--screenshot", str(screenshot))
    if ("stop: cycle-limit" not in cold or "resets: 0" not in cold
            or hashlib.sha256(screenshot.read_bytes()).hexdigest() != HOME_SHA256):
        raise RuntimeError("trampoline did not return to a normal Home boot")
    if home_flash.read_bytes()[16 + DATA_START:16 + HEADER + 44] != installed:
        raise RuntimeError("Archive trampoline changed during the first cold boot")
    repeated = run(output / "repeat.txt", str(cli), "run", str(bundle),
                   "--flash-file", str(home_flash), "--break", f"{ENTRY + 4:08x}",
                   "--max-cycles", "700000000")
    if f"stop: breakpoint pc=0x{ENTRY + 4:08x}" not in repeated or "resets: 0" not in repeated:
        raise RuntimeError("Archive trampoline did not execute after another RAM reset")

    # Use the same constructor overflow to restore an existing Home launcher
    # slot after reset. The visible callback runs from Archive, without an App
    # image or signature. It replaces SmartPad's slot rather than adding one.
    hook_data = bytearray(b"\xff" * HOOK_DATA_LENGTH)
    hook_data[:HEADER - original_start] = stock[16 + original_start:16 + HEADER]
    for offset, value in (
        (48, 0), (52, 0x0044BD6D), (56, HEADER), (60, 1),
        (64, 0), (68, 0x0038251B), (72, 0x2009ABC8),
        (76, 0x5A5A5A5A), (80, 0x0044BD6D), (84, 0x5A5A5A5A),
        (88, 3), (92, 0x2009ADE0), (96, 0), (100, 0x0060D5A4),
        (104, HOOK_ENTRY | 1),
    ):
        struct.pack_into("<I", hook_data, offset, value)
    hook, hook_disassembly = compile_payload(
        ROOT / "payload/archive_boot_hook.S", output / "hook-build")
    app, app_disassembly = compile_payload(
        ROOT / "payload/archive_app_probe.c", output / "app-build")
    (output / "hook-disassembly.txt").write_text(hook_disassembly, encoding="utf-8")
    (output / "app-disassembly.txt").write_text(app_disassembly, encoding="utf-8")
    if (len(hook) > 240 - ENTRY_OFFSET or len(app) > HOOK_DATA_LENGTH - 240
            or APP_CALLBACK != 0x00FFFF44 or HOOK_ENTRY != 0x00FFFEC4):
        raise RuntimeError("unexpected Archive hook layout")
    hook_data[ENTRY_OFFSET:ENTRY_OFFSET + len(hook)] = hook
    hook_data[240:240 + len(app)] = app
    hook_header = bytearray(stock[16 + HEADER:16 + HEADER + 44])
    struct.pack_into("<I", hook_header, 16, HOOK_DATA_LENGTH)
    struct.pack_into("<I", hook_header, 20, COPY_LENGTH)
    hook_record = hook_data + hook_header
    hook_encoded = "\n".join(
        "    .byte " + ",".join(f"0x{byte:02x}" for byte in hook_record[i:i + 16])
        for i in range(0, len(hook_record), 16))
    hook_asm = (template.replace("@TARGET@", f"0x{HOOK_DATA_START:08x}")
                .replace("@SIZE@", str(len(hook_record)))
                .replace("@RECORD_BYTES@", hook_encoded))
    hook_source = output / "hook-installer.S"
    hook_source.write_text(hook_asm, encoding="utf-8")
    hook_program = output / "HOOKBOOT.py"
    run(output / "hook-build.txt", "python", str(ROOT / "tools/build.py"),
        str(hook_source), "--output", str(hook_program))
    hook_flash = output / "hook-guest.flash"
    shutil.copyfile(baseline, hook_flash)
    hook_sent = output / "hook-sent.state"
    run(output / "hook-send.txt", str(sender), str(bundle), str(hook_flash),
        str(hook_program), "HOOKBOOT", str(hook_sent))
    hook_installed = run(output / "hook-install.txt", str(cli), "run", str(bundle),
                         "--flash-file", str(hook_flash), "--load-state", str(hook_sent),
                         "--keys", KEYS, "--max-cycles", "650000000")
    if "stop: cycle-limit" not in hook_installed or "resets: 0" not in hook_installed:
        raise RuntimeError("guest App-slot hook installer failed")
    if hook_flash.read_bytes()[16 + HOOK_DATA_START:16 + HEADER + 44] != hook_record:
        raise RuntimeError("guest did not write the exact App-slot hook record")

    hook_home_flash = output / "hook-home.flash"
    shutil.copyfile(hook_flash, hook_home_flash)
    hook_home_state = output / "hook-home.state"
    hook_screen = output / "hook-home.png"
    hook_cold = run(output / "hook-cold.txt", str(cli), "run", str(bundle),
                    "--flash-file", str(hook_home_flash), "--max-cycles", "700000000",
                    "--save-state", str(hook_home_state), "--screenshot", str(hook_screen))
    if ("stop: cycle-limit" not in hook_cold or "resets: 0" not in hook_cold
            or hashlib.sha256(hook_screen.read_bytes()).hexdigest() != HOME_SHA256):
        raise RuntimeError("App-slot hook did not cold-boot to Home")
    app_break_state = output / "app-break.state"
    app_stopped = run(output / "app-break.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(hook_home_flash), "--load-state", str(hook_home_state),
                      "--keys", APP_KEYS, "--break", f"{APP_CALLBACK + 2:08x}",
                      "--max-cycles", "300000000", "--save-state", str(app_break_state))
    if f"stop: breakpoint pc=0x{APP_CALLBACK + 2:08x}" not in app_stopped or "resets: 0" not in app_stopped:
        raise RuntimeError("Home did not call the unsigned Archive callback")
    app_registers = read_registers(cli, bundle, hook_home_flash, app_break_state, (15,))
    if app_registers[15] != APP_CALLBACK + 2:
        raise RuntimeError(f"unexpected Archive callback registers: {app_registers}")
    app_screen = output / "app-screen.png"
    app_result = run(output / "app-screen.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(hook_home_flash), "--load-state", str(hook_home_state),
                     "--keys", APP_KEYS, "--max-cycles", "300000000",
                     "--screenshot", str(app_screen))
    if ("stop: cycle-limit" not in app_result or "resets: 0" not in app_result
            or hashlib.sha256(app_screen.read_bytes()).hexdigest() != APP_SCREEN_SHA256):
        raise RuntimeError("unsigned Archive callback did not draw its expected UI")

    result = {
        "archive_record_start": f"0x{DATA_START:08x}",
        "archive_thumb_entry": f"0x{ENTRY:08x}",
        "archive_record_guard": "00000000",
        "guard_match_required": False,
        "fresh_boot_entry_register_r12": registers[12],
        "fresh_boot_returned_to_home": True,
        "second_fresh_boot_reached_entry": True,
        "existing_home_app_slot_callback": f"0x{APP_CALLBACK:08x}",
        "unsigned_archive_callback_executed": True,
        "unsigned_archive_callback_visible": True,
        "hardware_verified": False,
        "unsigned_app_installed": False,
        "evidence_dir": str(output),
    }
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
