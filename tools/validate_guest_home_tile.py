"""Guest-install a seventeenth Home tile through an Archive SysTick hook.

Requires validate_boot_persistence.py evidence. Emulator only. The tile copies
SmartPad's icon but has its own title and Archive callback screen.
It is not an installed App image.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import socket
import struct
import subprocess
import tempfile
from pathlib import Path

from audit_launcher_registry import ROOT, audit
from build import compile_payload
from trace_boot_validation import rsp_packet
from validate_archive_wrap import HOME_SHA256, KEYS, run


HEADER = 0x00FFFFD4
LENGTH = 512
START = HEADER - LENGTH
APP = START + 304
TITLE = START + 288
TICK = START + 352
OPEN_SCREEN_SHA256 = "e6e9a23b9f8ab5ff87eb52340efba8c15b60b732dbca44f4cbf8968ff90aa2e2"
SELECTED_SCREEN_SHA256 = "b11829fccb646ad6a88f49fc3c8a29e74ebaaa75b1454c0d919f9e26f52f88a2"
STOCK_SMARTPAD_SELECTED_SHA256 = "ac7b863edff07a9e6ee510a5f61e28e29538cf748fe43d2560d93f23b7f8ce2a"
LOCALE_TABLE = 0x20142000
CUSTOM_TITLE_ID = 0x1A79


def inspect(cli: Path, bundle: Path, flash: Path, state: Path) -> tuple[int, ...]:
    process = subprocess.Popen(
        [str(cli), "run", str(bundle), "--flash-file", str(flash),
         "--load-state", str(state), "--gdb", "0"], cwd=ROOT,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert process.stderr is not None
        line = process.stderr.readline()
        match = re.search(r"127\.0\.0\.1:(\d+)", line)
        if not match:
            raise RuntimeError(f"GDB startup failed: {line}")
        with socket.create_connection(("127.0.0.1", int(match.group(1))), timeout=10) as sock:
            sock.settimeout(10)
            count = int.from_bytes(bytes.fromhex(rsp_packet(sock, "m20140500,4")), "little")
            vtor = int.from_bytes(bytes.fromhex(rsp_packet(sock, "me000ed08,4")), "little")
            vector = int.from_bytes(bytes.fromhex(rsp_packet(sock, "m2014003c,4")), "little")
            source_count = int.from_bytes(bytes.fromhex(rsp_packet(sock, "m200a74f0,2")), "little")
            grid_count = int.from_bytes(bytes.fromhex(rsp_packet(sock, "m200e6508,2")), "little")
            grid_shape = int.from_bytes(bytes.fromhex(rsp_packet(sock, "m200e650c,4")), "little")
            descriptor = bytes.fromhex(rsp_packet(sock, "m200e6480,10"))
            source_descriptor = bytes.fromhex(rsp_packet(sock, "m200a74d0,10"))
            locale_table = int.from_bytes(bytes.fromhex(rsp_packet(sock, "m200a7f98,4")), "little")
            title_pointer = int.from_bytes(bytes.fromhex(
                rsp_packet(sock, f"m{LOCALE_TABLE + CUSTOM_TITLE_ID * 4:08x},4")), "little")
            rsp_packet(sock, "D")
        process.wait(timeout=5)
        if (descriptor != source_descriptor or descriptor[8:12] != bytes.fromhex("01000100")
                or int.from_bytes(descriptor[4:6], "little") != CUSTOM_TITLE_ID):
            raise RuntimeError("seventeenth grid descriptor does not dispatch index 0")
        return count, vtor, vector, source_count, grid_count, grid_shape, locale_table, title_pointer
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence_dir", type=Path)
    parser.add_argument("--bundle", type=Path, default=ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--target", type=Path, default=ROOT.parent / "ti84evo-emu/target/release")
    args = parser.parse_args()
    source, bundle, target = args.evidence_dir.resolve(), args.bundle.resolve(), args.target.resolve()
    audit(bundle)
    summary = json.loads((source / "summary.json").read_text(encoding="utf-8"))
    if not summary.get("index0_valid_in_app_enumerator"):
        parser.error("input evidence does not establish the index-0 record")
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    for binary in (cli, sender):
        if not binary.is_file():
            parser.error(f"missing emulator tool: {binary}")
    output = Path(tempfile.mkdtemp(prefix="guest-vector-", dir=source))
    hook, hook_disassembly = compile_payload(ROOT / "payload/archive_boot_home_tile.S", output / "hook-build")
    tick, tick_disassembly = compile_payload(ROOT / "payload/systick_home_tile.S", output / "tick-build")
    app, app_disassembly = compile_payload(ROOT / "payload/archive_home_screen.c", output / "app-build")
    for name, disassembly in (("hook", hook_disassembly), ("tick", tick_disassembly),
                              ("app", app_disassembly)):
        (output / f"{name}-disassembly.txt").write_text(disassembly, encoding="utf-8")
    if (len(hook) > 288 - 112 or len(app) > 48 or len(tick) > LENGTH - 352
            or APP != 0x00FFFF04 or TITLE != 0x00FFFEF4 or TICK != 0x00FFFF34):
        raise RuntimeError("Archive payloads overlap")
    old = (source / "slot0-guest.flash").read_bytes()
    old_data = old[16 + HEADER - 384:16 + HEADER]
    old_header = bytearray(old[16 + HEADER:16 + HEADER + 44])
    if (len(old_data) != 384 or old_header[:4] != b"2TE#"
            or struct.unpack_from("<I", old_header, 16)[0] != 384):
        raise RuntimeError("unexpected parent Archive record")
    data = bytearray(b"\xff" * LENGTH)
    data[:112] = old_data[:112]
    struct.pack_into("<I", data, 104, (START + 112) | 1)
    data[112:112 + len(hook)] = hook
    data[304:304 + len(app)] = app
    data[288:288 + len(b"EVOAPP\0")] = b"EVOAPP\0"
    data[352:352 + len(tick)] = tick
    struct.pack_into("<I", old_header, 16, LENGTH)
    record = data + old_header
    encoded = "\n".join("    .byte " + ",".join(f"0x{x:02x}" for x in record[i:i + 16])
                        for i in range(0, len(record), 16))
    template = (ROOT / "payload/archive_direct_forge.S.in").read_text(encoding="utf-8")
    installer = output / "installer.S"
    installer.write_text(template.replace("@TARGET@", f"0x{START:08x}")
                         .replace("@SIZE@", str(len(record)))
                         .replace("@RECORD_BYTES@", encoded), encoding="utf-8")
    program = output / "SLOTVEC.py"
    run(output / "build.txt", "python", str(ROOT / "tools/build.py"),
        str(installer), "--output", str(program))
    flash = output / "guest.flash"
    shutil.copyfile(source / "baseline.flash", flash)
    sent = output / "sent.state"
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(program), "SLOTVEC", str(sent))
    installed = run(output / "install.txt", str(cli), "run", str(bundle),
                    "--flash-file", str(flash), "--load-state", str(sent),
                    "--keys", KEYS, "--max-cycles", "650000000")
    if ("resets: 0" not in installed or "stop: cycle-limit" not in installed
            or flash.read_bytes()[16 + START:16 + HEADER + 44] != record):
        raise RuntimeError("guest did not install the exact vector boot record")
    cold_flash = output / "cold.flash"
    shutil.copyfile(flash, cold_flash)
    state, screen = output / "home.state", output / "home.png"
    cold = run(output / "cold.txt", str(cli), "run", str(bundle),
               "--flash-file", str(cold_flash), "--max-cycles", "700000000",
               "--save-state", str(state), "--screenshot", str(screen))
    if ("resets: 0" not in cold or "stop: cycle-limit" not in cold
            or hashlib.sha256(screen.read_bytes()).hexdigest() != HOME_SHA256):
        raise RuntimeError("guest vector hook did not return to stock Home")
    count, vtor, vector, source_count, grid_count, grid_shape, locale_table, title_pointer = inspect(
        cli, bundle, cold_flash, state)
    if (count < 100 or vtor != 0x20140000 or vector != TICK | 1
            or source_count != 17 or grid_count != 17 or grid_shape != 0x00050001
            or locale_table != LOCALE_TABLE or title_pointer != TITLE):
        raise RuntimeError("guest Home tile setup failed on fresh boot")
    repeat_flash = output / "repeat.flash"
    shutil.copyfile(cold_flash, repeat_flash)
    repeat_state, repeat_screen = output / "repeat.state", output / "repeat.png"
    repeated = run(output / "repeat.txt", str(cli), "run", str(bundle),
                   "--flash-file", str(repeat_flash), "--max-cycles", "700000000",
                   "--save-state", str(repeat_state), "--screenshot", str(repeat_screen))
    if ("resets: 0" not in repeated or "stop: cycle-limit" not in repeated
            or hashlib.sha256(repeat_screen.read_bytes()).hexdigest() != HOME_SHA256
            or repeat_flash.read_bytes()[16 + START:16 + HEADER + 44] != record):
        raise RuntimeError("guest vector hook did not survive another fresh boot")
    repeat_count, repeat_vtor, repeat_vector, repeat_source, repeat_grid, repeat_shape, repeat_locale, repeat_title = inspect(
        cli, bundle, repeat_flash, repeat_state)
    if (repeat_count < 100 or repeat_vtor != 0x20140000 or repeat_vector != TICK | 1
            or repeat_source != 17 or repeat_grid != 17 or repeat_shape != 0x00050001
            or repeat_locale != LOCALE_TABLE or repeat_title != TITLE):
        raise RuntimeError("repeated boot did not restore Home tile")
    selected_hashes = []
    for label, boot_flash, boot_state in (("cold", cold_flash, state),
                                           ("repeat", repeat_flash, repeat_state)):
        selected_flash = output / f"{label}-selected.flash"
        shutil.copyfile(boot_flash, selected_flash)
        selected_screen = output / f"{label}-selected.png"
        selected = run(output / f"{label}-selected.txt", str(cli), "run", str(bundle),
                       "--flash-file", str(selected_flash), "--load-state", str(boot_state),
                       "--keys", "down down down down wait=300", "--max-cycles", "300000000",
                       "--screenshot", str(selected_screen))
        selected_hash = hashlib.sha256(selected_screen.read_bytes()).hexdigest()
        if "resets: 0" not in selected or selected_hash != SELECTED_SCREEN_SHA256:
            raise RuntimeError(f"fifth-row tile not selectable after {label} boot")
        selected_hashes.append(selected_hash)
    if selected_hashes[0] != selected_hashes[1]:
        raise RuntimeError("fifth-row selection differs across fresh boots")
    stock_flash = output / "stock-smartpad.flash"
    shutil.copyfile(cold_flash, stock_flash)
    stock_screen = output / "stock-smartpad.png"
    stock_selected = run(output / "stock-smartpad.txt", str(cli), "run", str(bundle),
                         "--flash-file", str(stock_flash), "--load-state", str(state),
                         "--keys", "down down down right right wait=300",
                         "--max-cycles", "300000000", "--screenshot", str(stock_screen))
    if ("resets: 0" not in stock_selected or
            hashlib.sha256(stock_screen.read_bytes()).hexdigest() != STOCK_SMARTPAD_SELECTED_SHA256):
        raise RuntimeError("stock SmartPad tile changed after locale table relocation")
    launch_flash = output / "launch.flash"
    shutil.copyfile(cold_flash, launch_flash)
    launch = run(output / "launch.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(launch_flash), "--load-state", str(state),
                 "--keys", "down down down down enter wait=300", "--break", f"{APP + 2:08x}",
                 "--max-cycles", "300000000")
    if f"stop: breakpoint pc=0x{APP + 2:08x}" not in launch or "resets: 0" not in launch:
        raise RuntimeError("fifth-row tile did not reach Archive callback")
    for label, boot_flash, boot_state in (("cold", cold_flash, state),
                                           ("repeat", repeat_flash, repeat_state)):
        screen_flash = output / f"{label}-open.flash"
        shutil.copyfile(boot_flash, screen_flash)
        open_screen = output / f"{label}-open.png"
        opened = run(output / f"{label}-open.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(screen_flash), "--load-state", str(boot_state),
                     "--keys", "down down down down enter wait=300",
                     "--max-cycles", "300000000", "--screenshot", str(open_screen))
        if ("resets: 0" not in opened or
                hashlib.sha256(open_screen.read_bytes()).hexdigest() != OPEN_SCREEN_SHA256):
            raise RuntimeError(f"independent Archive screen failed after {label} boot")
    result = {"guest_installed_vector": True, "fresh_boot_systick_entries": count,
              "repeat_fresh_boot_systick_entries": repeat_count,
              "fresh_boot_home": True, "fresh_boot_resets": 0,
              "repeat_fresh_boot_home": True, "repeat_fresh_boot_resets": 0,
              "guest_installed_home_tile": True, "repeat_boot_home_tile": True,
              "fifth_row_selectable": True, "new_tile_reached_archive_callback": True,
              "independent_archive_screen_visible": True,
              "independent_home_title_visible": True,
              "stock_smartpad_title_preserved": True,
              "open_screen_sha256": OPEN_SCREEN_SHA256,
              "selected_screen_sha256": selected_hashes[0],
              "genuine_unsigned_app_installed": False, "hardware_verified": False,
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
