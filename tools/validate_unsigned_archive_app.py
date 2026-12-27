"""Guest-install and launch an unsigned native App image from Archive flash.

This uses the persistent Archive boot hook to register the image's launcher
record after secure boot. It does not install an App through the OS update path
or disable the signature verifier. Emulator only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import socket
import struct
import subprocess
import tempfile

from audit_launcher_registry import ROOT, audit
from build import compile_payload
from build_unsigned_app_image import build_image
from relocate_stock_smartpad import build_image as relocate_smartpad
from trace_boot_validation import rsp_packet
from validate_archive_wrap import HOME_SHA256, KEYS, run
from validate_guest_home_tile import (LOCALE_TABLE, SELECTED_SCREEN_SHA256,
                                      STOCK_SMARTPAD_SELECTED_SHA256, inspect)


HEADER = 0x00FFFFD4  # Guest-created holder and parent boot-template header.
HOLDER_LENGTH = 1536
HOLDER_START = HEADER - HOLDER_LENGTH
BOOT_HEADER = HOLDER_START - 44
LENGTH = 512
START = BOOT_HEADER - LENGTH
TITLE = START + 288
TICK = START + 352
IMAGE_OFFSET = 128
IMAGE_VMA = HOLDER_START + IMAGE_OFFSET
RECORD = IMAGE_VMA + 0x40
CALLBACK = IMAGE_VMA + 0x80
APP_SCREEN_SHA256 = "7193f8ac4563bec8795383bf6815a323c42ad305413b503cc6e7d98feb7d8afb"
SMARTPAD_OPEN_SHA256 = "4272f3c6005446a8e47a692233b34e49261124fd42edea340baafa64fcea016a"
PREFLIGHT_OCCUPIED_SHA256 = "6fa6f4f6d25b491d0572bff3ced0f5a400c00217de0386f56b6491ca8d9dda6a"
PREFLIGHT_WRONG_OS_SHA256 = "66892a5f4421670a51c9f9e36739d5bb51650d6c5c1ef39b38523236c5a8b929"


def encoded(raw: bytes) -> str:
    return "\n".join("    .byte " + ",".join(f"0x{x:02x}" for x in raw[i:i + 16])
                     for i in range(0, len(raw), 16))


def launcher_pointer(cli: Path, bundle: Path, flash: Path, state: Path) -> int:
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
            pointer = int.from_bytes(bytes.fromhex(rsp_packet(sock, "m200a75c0,4")), "little")
            rsp_packet(sock, "D")
        process.wait(timeout=5)
        return pointer
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence_dir", type=Path)
    parser.add_argument("--bundle", type=Path, default=ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--target", type=Path, default=ROOT.parent / "ti84evo-emu/target/release")
    parser.add_argument("--stock-smartpad", action="store_true",
                        help="relocate supplied stock SmartPad code as an unsigned Archive App")
    parser.add_argument("--native-source", type=Path,
                        help="native C or Thumb source for an original unsigned App")
    parser.add_argument("--native-name", default="EvoApp")
    parser.add_argument("--native-app-id", type=lambda value: int(value, 0), default=0xB9)
    parser.add_argument("--expected-open-sha256",
                        help="optional screenshot hash for a custom native App")
    parser.add_argument("--expected-selected-sha256",
                        help="optional Home selection screenshot hash for a custom App title")
    parser.add_argument("--expected-up-sha256",
                        help="optional screenshot hash after pressing Up inside a native App")
    parser.add_argument("--expect-yequ-quit", action="store_true",
                        help="check that Y= exits the native App to Home")
    parser.add_argument("--installer-output", type=Path,
                        help="copy the emulator-validated Python installer here for review; hardware unverified")
    args = parser.parse_args()
    if args.stock_smartpad and args.native_source:
        parser.error("--stock-smartpad and --native-source are separate image sources")
    source, bundle, target = args.evidence_dir.resolve(), args.bundle.resolve(), args.target.resolve()
    audit(bundle)
    summary = json.loads((source / "summary.json").read_text(encoding="utf-8"))
    if not summary.get("index0_valid_in_app_enumerator"):
        parser.error("input evidence does not establish launcher index 0")
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    for binary in (cli, sender):
        if not binary.is_file():
            parser.error(f"missing emulator tool: {binary}")

    output = Path(tempfile.mkdtemp(prefix="unsigned-archive-app-", dir=ROOT / ".build"))
    baseline = (source / "baseline.flash").read_bytes()
    if baseline[16 + START:16 + HEADER + 44] != b"\xff" * (HEADER + 44 - START):
        raise RuntimeError("unsigned App holder target is not erased Archive flash")
    holder_source = output / "APPIMG.py"
    holder_source.write_bytes(b"#" + b"A" * 1502 + b"\n")
    holder_flash = output / "holder-source.flash"
    shutil.copyfile(source / "baseline.flash", holder_flash)
    run(output / "holder-send.txt", str(sender), str(bundle), str(holder_flash),
        str(holder_source), "APPIMG", str(output / "holder-source.state"), "--archive")
    holder_original = holder_flash.read_bytes()
    holder_length = struct.unpack_from("<I", holder_original, 16 + HEADER + 16)[0]
    holder_data = bytearray(holder_original[16 + HEADER - holder_length:16 + HEADER])
    holder_header = holder_original[16 + HEADER:16 + HEADER + 44]
    if (holder_length != HOLDER_LENGTH or len(holder_data) != HOLDER_LENGTH or
            holder_header[:4] != b"2TE#" or
            struct.unpack_from("<I", holder_data, 12)[0] != HOLDER_LENGTH - 8 or
            holder_data[20:27] != b"APPIMG\0"):
        raise RuntimeError("guest did not create the expected Archive holder record")
    if args.stock_smartpad:
        image, manifest = relocate_smartpad(bundle, IMAGE_VMA)
        callback = IMAGE_VMA + 0x8C
        expected_app_screen = SMARTPAD_OPEN_SHA256
        title_text = "EVOAPP"
    else:
        native_source = (args.native_source or ROOT / "payload/unsigned_app.c").resolve()
        image, manifest = build_image(native_source, output / "app-build", IMAGE_VMA,
                                      name=args.native_name, app_id=args.native_app_id)
        callback = CALLBACK
        expected_app_screen = args.expected_open_sha256
        if expected_app_screen is None and args.native_source is None and args.native_name == "EvoApp":
            expected_app_screen = APP_SCREEN_SHA256
        title_text = ("EVOAPP" if args.native_source is None and args.native_name == "EvoApp"
                      else args.native_name)
    try:
        title_bytes = title_text.encode("ascii") + b"\0"
    except UnicodeEncodeError as exc:
        raise ValueError("Home tile title must be ASCII") from exc
    if len(title_bytes) > 64:
        raise ValueError("Home tile title exceeds the Archive boot record slot")
    if IMAGE_OFFSET + len(image) > HOLDER_LENGTH:
        raise RuntimeError("unsigned App image exceeds its Archive holder")
    holder_data[IMAGE_OFFSET:IMAGE_OFFSET + len(image)] = image
    holder_record = bytes(holder_data + holder_header)
    (output / "unsigned-app-image.bin").write_bytes(image)
    hook, hook_disassembly = compile_payload(
        ROOT / "payload/archive_boot_home_tile.S", output / "hook-build",
        (f"EVO_UNSIGNED_APP_RECORD=0x{RECORD:08x}",
         f"EVO_HOME_TITLE_VMA=0x{TITLE:08x}",
         f"EVO_HOME_TICK_VMA=0x{TICK | 1:08x}",
         f"EVO_ARCHIVE_BOOT_HEADER=0x{BOOT_HEADER:08x}",
         "EVO_ARCHIVE_CONTINUE=1"))
    tick, tick_disassembly = compile_payload(
        ROOT / "payload/systick_home_tile.S", output / "tick-build")
    (output / "hook-disassembly.txt").write_text(hook_disassembly, encoding="utf-8")
    (output / "tick-disassembly.txt").write_text(tick_disassembly, encoding="utf-8")
    if (len(hook) > 288 - 112 or len(tick) > LENGTH - 352 or
            TITLE != 0x00FFF8C8 or TICK != 0x00FFF908 or
            int(manifest["record_vma"], 16) != RECORD or
            int(manifest["callback_vma"], 16) != callback | 1):
        raise RuntimeError("unsigned App or boot payload layout mismatch")

    old = (source / "slot0-guest.flash").read_bytes()
    old_data = old[16 + HEADER - 384:16 + HEADER]
    old_header = bytearray(old[16 + HEADER:16 + HEADER + 44])
    if (len(old_data) != 384 or old_header[:4] != b"2TE#" or
            struct.unpack_from("<I", old_header, 16)[0] != 384):
        raise RuntimeError("unexpected parent Archive boot record")
    data = bytearray(b"\xff" * LENGTH)
    data[:112] = old_data[:112]
    struct.pack_into("<I", data, 104, (START + 112) | 1)
    data[112:112 + len(hook)] = hook
    data[288:288 + len(title_bytes)] = title_bytes
    data[352:352 + len(tick)] = tick
    struct.pack_into("<I", old_header, 16, LENGTH)
    boot_record = bytes(data + old_header)

    template = (ROOT / "payload/archive_install_unsigned_app.S.in").read_text(encoding="utf-8")
    installer = output / "installer.S"
    installer.write_text(template.replace("@HOLDER_TARGET@", f"0x{HOLDER_START:08x}")
                         .replace("@HOLDER_SIZE@", str(len(holder_record)))
                         .replace("@HOLDER_BYTES@", encoded(holder_record))
                         .replace("@BOOT_TARGET@", f"0x{START:08x}")
                         .replace("@BOOT_SIZE@", str(len(boot_record)))
                         .replace("@BOOT_BYTES@", encoded(boot_record)), encoding="utf-8")
    program = output / "UNSIGNED.py"
    run(output / "build.txt", "python", str(ROOT / "tools/build.py"),
        str(installer), "--output", str(program))
    flash = output / "guest.flash"
    shutil.copyfile(source / "baseline.flash", flash)
    sent = output / "sent.state"
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(program), "UNSIGNED", str(sent))
    installed = run(output / "install.txt", str(cli), "run", str(bundle),
                    "--flash-file", str(flash), "--load-state", str(sent),
                    "--keys", KEYS, "--max-cycles", "650000000")
    current = flash.read_bytes()
    if ("stop: cycle-limit" not in installed or "resets: 0" not in installed or
            current[16 + HOLDER_START:16 + HEADER + 44] != holder_record or
            current[16 + START:16 + HOLDER_START] != boot_record or
            current[16 + 0x380000:16 + 0x680000] != baseline[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("guest did not install the unsigned image and boot record")

    result = {"guest_installed_unsigned_image": True,
              "app_source": "relocated_stock_smartpad" if args.stock_smartpad else
                            (str(native_source) if args.native_source else "native_demo"),
              "home_title": title_text,
              "image_sha256": hashlib.sha256(image).hexdigest(),
              "image_manifest": manifest, "fresh_boots": []}
    for label in ("cold", "repeat"):
        boot_flash = output / f"{label}.flash"
        shutil.copyfile(flash, boot_flash)
        home_state = output / f"{label}.state"
        home_screen = output / f"{label}.png"
        boot = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                   "--flash-file", str(boot_flash), "--max-cycles", "700000000",
                   "--save-state", str(home_state), "--screenshot", str(home_screen))
        if ("resets: 0" not in boot or "stop: cycle-limit" not in boot or
                hashlib.sha256(home_screen.read_bytes()).hexdigest() != HOME_SHA256 or
                boot_flash.read_bytes()[16 + HOLDER_START:16 + HEADER + 44] != holder_record or
                launcher_pointer(cli, bundle, boot_flash, home_state) != RECORD):
            raise RuntimeError(f"unsigned App did not survive {label} fresh boot")
        (count, vtor, vector, source_count, grid_count, shape,
         locale_table, title_pointer) = inspect(cli, bundle, boot_flash, home_state)
        if (count < 100 or vtor != 0x20140000 or vector != TICK | 1 or
                source_count != 17 or grid_count != 17 or shape != 0x00050001 or
                locale_table != LOCALE_TABLE or title_pointer != TITLE):
            raise RuntimeError(f"unsigned App tile was not restored on {label} boot")
        selected_flash = output / f"{label}-selected.flash"
        shutil.copyfile(boot_flash, selected_flash)
        selected_screen = output / f"{label}-selected.png"
        selected = run(output / f"{label}-selected.txt", str(cli), "run", str(bundle),
                       "--flash-file", str(selected_flash), "--load-state", str(home_state),
                       "--keys", "down down down down wait=300", "--max-cycles", "300000000",
                       "--screenshot", str(selected_screen))
        selected_sha256 = hashlib.sha256(selected_screen.read_bytes()).hexdigest()
        expected_selected = (args.expected_selected_sha256 or
                             (SELECTED_SCREEN_SHA256 if title_text == "EVOAPP" else None))
        if ("resets: 0" not in selected or
                (selected_sha256 != expected_selected if expected_selected
                 else selected_sha256 == HOME_SHA256)):
            raise RuntimeError(f"unsigned App tile selection failed on {label} boot")
        launch_flash = output / f"{label}-launch.flash"
        shutil.copyfile(boot_flash, launch_flash)
        launched = run(output / f"{label}-launch.txt", str(cli), "run", str(bundle),
                       "--flash-file", str(launch_flash), "--load-state", str(home_state),
                       "--keys", "down down down down enter wait=300",
                       "--break", f"{callback:08x}", "--max-cycles", "300000000")
        if ("resets: 0" not in launched or
                f"stop: breakpoint pc=0x{callback:08x}" not in launched):
            raise RuntimeError(f"unsigned App callback was not reached on {label} boot")
        screen_flash = output / f"{label}-open.flash"
        shutil.copyfile(boot_flash, screen_flash)
        open_screen = output / f"{label}-open.png"
        opened = run(output / f"{label}-open.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(screen_flash), "--load-state", str(home_state),
                     "--keys", "down down down down enter wait=300",
                     "--max-cycles", "300000000", "--screenshot", str(open_screen))
        open_sha256 = hashlib.sha256(open_screen.read_bytes()).hexdigest()
        if ("resets: 0" not in opened or
                (open_sha256 != expected_app_screen if expected_app_screen
                 else open_sha256 == HOME_SHA256)):
            raise RuntimeError(f"unsigned App screen failed on {label} boot")
        result["fresh_boots"].append({"boot": label, "systick_entries": count,
                                      "callback_reached": True, "screen_visible": True,
                                      "selected_sha256": selected_sha256,
                                      "open_sha256": open_sha256})

    stock_flash = output / "stock-smartpad.flash"
    shutil.copyfile(output / "cold.flash", stock_flash)
    stock_screen = output / "stock-smartpad.png"
    stock_selected = run(output / "stock-smartpad.txt", str(cli), "run", str(bundle),
                         "--flash-file", str(stock_flash), "--load-state", str(output / "cold.state"),
                         "--keys", "down down down right right wait=300",
                         "--max-cycles", "300000000", "--screenshot", str(stock_screen))
    if ("resets: 0" not in stock_selected or
            hashlib.sha256(stock_screen.read_bytes()).hexdigest() != STOCK_SMARTPAD_SELECTED_SHA256):
        raise RuntimeError("stock SmartPad tile changed")
    if args.stock_smartpad:
        stock_open_flash = output / "stock-smartpad-open.flash"
        shutil.copyfile(output / "cold.flash", stock_open_flash)
        stock_open_screen = output / "stock-smartpad-open.png"
        stock_open = run(output / "stock-smartpad-open.txt", str(cli), "run", str(bundle),
                         "--flash-file", str(stock_open_flash),
                         "--load-state", str(output / "cold.state"),
                         "--keys", "down down down right right enter wait=300",
                         "--max-cycles", "300000000", "--screenshot", str(stock_open_screen))
        if ("resets: 0" not in stock_open or
                stock_open_screen.read_bytes() != (output / "cold-open.png").read_bytes()):
            raise RuntimeError("relocated SmartPad opening screen differs from stock SmartPad")
        result["stock_smartpad_open_matches_archive"] = True
        quit_screens = []
        for label, keys in (
                ("relocated", "down down down down enter wait=300 yequ wait=300"),
                ("stock", "down down down right right enter wait=300 yequ wait=300")):
            quit_flash = output / f"{label}-smartpad-quit.flash"
            shutil.copyfile(output / "cold.flash", quit_flash)
            quit_screen = output / f"{label}-smartpad-quit.png"
            quit_report = run(output / f"{label}-smartpad-quit.txt", str(cli), "run",
                              str(bundle), "--flash-file", str(quit_flash),
                              "--load-state", str(output / "cold.state"),
                              "--keys", keys, "--max-cycles", "420000000",
                              "--screenshot", str(quit_screen))
            if ("resets: 0" not in quit_report or
                    hashlib.sha256(quit_screen.read_bytes()).hexdigest() != HOME_SHA256):
                raise RuntimeError(f"{label} SmartPad did not quit to Home")
            quit_screens.append(quit_screen.read_bytes())
        if quit_screens[0] != quit_screens[1]:
            raise RuntimeError("relocated SmartPad quit screen differs from stock")
        result["stock_smartpad_quit_matches_archive"] = True
    if args.expected_up_sha256:
        up_flash = output / "native-up.flash"
        shutil.copyfile(output / "cold.flash", up_flash)
        up_screen = output / "native-up.png"
        up_report = run(output / "native-up.txt", str(cli), "run", str(bundle),
                        "--flash-file", str(up_flash),
                        "--load-state", str(output / "cold.state"),
                        "--keys", "down down down down enter wait=300 up wait=300",
                        "--max-cycles", "420000000", "--screenshot", str(up_screen))
        up_sha256 = hashlib.sha256(up_screen.read_bytes()).hexdigest()
        if "resets: 0" not in up_report or up_sha256 != args.expected_up_sha256:
            raise RuntimeError("native App Up interaction did not match its expected screen")
        result["up_screen_sha256"] = up_sha256
    if args.expect_yequ_quit:
        quit_flash = output / "native-quit.flash"
        shutil.copyfile(output / "cold.flash", quit_flash)
        quit_screen = output / "native-quit.png"
        quit_report = run(output / "native-quit.txt", str(cli), "run", str(bundle),
                          "--flash-file", str(quit_flash),
                          "--load-state", str(output / "cold.state"),
                          "--keys", "down down down down enter wait=300 up wait=300 yequ wait=300",
                          "--max-cycles", "550000000", "--screenshot", str(quit_screen))
        if ("resets: 0" not in quit_report or
                hashlib.sha256(quit_screen.read_bytes()).hexdigest() != HOME_SHA256):
            raise RuntimeError("native App Y= action did not return to Home")
        result["yequ_quit_returned_home"] = True
    directory_flash = output / "directory.flash"
    shutil.copyfile(output / "cold.flash", directory_flash)
    directory = run(output / "directory.txt", str(sender), str(bundle),
                    str(directory_flash), str(output / "directory.cbor"), "UNUSED",
                    str(output / "directory.state"), "--app-directory")
    holder_listed = "APPIMG type=15 archived=true" in directory
    if not holder_listed:
        raise RuntimeError("unsigned App holder is missing from the guest variable directory")
    pressure_source = output / "PRESSURE.py"
    pressure_source.write_bytes(b"#" + b"A" * 9000 + b"\n")
    pressure_flash = output / "archive-pressure.flash"
    shutil.copyfile(output / "cold.flash", pressure_flash)
    run(output / "archive-pressure-send.txt", str(sender), str(bundle),
        str(pressure_flash), str(pressure_source), "PADTEST",
        str(output / "archive-pressure.state"), "--archive")
    pressure_bytes = pressure_flash.read_bytes()
    if (pressure_bytes[16 + HOLDER_START:16 + HEADER + 44] != holder_record or
            pressure_bytes[16 + START:16 + HOLDER_START] != boot_record):
        raise RuntimeError("normal Archive allocation changed the unsigned App holder")
    pressure_directory_flash = output / "archive-pressure-directory.flash"
    shutil.copyfile(pressure_flash, pressure_directory_flash)
    pressure_directory = run(output / "archive-pressure-directory.txt", str(sender),
                             str(bundle), str(pressure_directory_flash),
                             str(output / "archive-pressure-directory.cbor"), "UNUSED",
                             str(output / "archive-pressure-directory.state"),
                             "--app-directory")
    pressure_variable_listed = "PADTEST type=15 archived=true" in pressure_directory
    if not pressure_variable_listed:
        raise RuntimeError("Archive iterator did not list the program below the boot hook")
    control_flash = output / "archive-pressure-control.flash"
    shutil.copyfile(source / "baseline.flash", control_flash)
    run(output / "archive-pressure-control-send.txt", str(sender), str(bundle),
        str(control_flash), str(pressure_source), "PADTEST",
        str(output / "archive-pressure-control-send.state"), "--archive")
    control_directory = run(output / "archive-pressure-control-directory.txt", str(sender),
                            str(bundle), str(control_flash),
                            str(output / "archive-pressure-control-directory.cbor"), "UNUSED",
                            str(output / "archive-pressure-control-directory.state"),
                            "--app-directory")
    if "PADTEST type=15 archived=true" not in control_directory:
        raise RuntimeError("baseline Archive control did not list PADTEST")
    pressure_boot_flash = output / "archive-pressure-boot.flash"
    shutil.copyfile(pressure_flash, pressure_boot_flash)
    pressure_state = output / "archive-pressure-boot.state"
    pressure_boot = run(output / "archive-pressure-boot.txt", str(cli), "run", str(bundle),
                        "--flash-file", str(pressure_boot_flash), "--max-cycles", "700000000",
                        "--save-state", str(pressure_state))
    if ("resets: 0" not in pressure_boot or
            launcher_pointer(cli, bundle, pressure_boot_flash, pressure_state) != RECORD):
        raise RuntimeError("unsigned App registration failed after normal Archive allocation")
    second_source = output / "MOREPAD.py"
    second_source.write_bytes(b"#" + b"B" * 1022 + b"\n")
    second_flash = output / "archive-second.flash"
    shutil.copyfile(pressure_flash, second_flash)
    run(output / "archive-second-send.txt", str(sender), str(bundle),
        str(second_flash), str(second_source), "MOREPAD",
        str(output / "archive-second-send.state"), "--archive")
    second_bytes = second_flash.read_bytes()
    if (second_bytes[16 + HOLDER_START:16 + HEADER + 44] != holder_record or
            second_bytes[16 + START:16 + HOLDER_START] != boot_record):
        raise RuntimeError("repeated Archive allocation changed the unsigned App records")
    second_directory_flash = output / "archive-second-directory.flash"
    shutil.copyfile(second_flash, second_directory_flash)
    second_directory = run(output / "archive-second-directory.txt", str(sender),
                           str(bundle), str(second_directory_flash),
                           str(output / "archive-second-directory.cbor"), "UNUSED",
                           str(output / "archive-second-directory.state"),
                           "--app-directory")
    if ("APPIMG type=15 archived=true" not in second_directory or
            "PADTEST type=15 archived=true" not in second_directory or
            "MOREPAD type=15 archived=true" not in second_directory):
        raise RuntimeError("repeated Archive allocations are not visible in the directory")
    second_boot_flash = output / "archive-second-boot.flash"
    shutil.copyfile(second_flash, second_boot_flash)
    second_state = output / "archive-second-boot.state"
    second_boot = run(output / "archive-second-boot.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(second_boot_flash), "--max-cycles", "700000000",
                      "--save-state", str(second_state))
    if ("resets: 0" not in second_boot or
            launcher_pointer(cli, bundle, second_boot_flash, second_state) != RECORD):
        raise RuntimeError("unsigned App registration failed after repeated Archive allocation")
    second_launch_flash = output / "archive-second-launch.flash"
    shutil.copyfile(second_boot_flash, second_launch_flash)
    second_launch = run(output / "archive-second-launch.txt", str(cli), "run", str(bundle),
                        "--flash-file", str(second_launch_flash),
                        "--load-state", str(second_state),
                        "--keys", "down down down down enter wait=300",
                        "--break", f"{callback:08x}", "--max-cycles", "300000000")
    if ("resets: 0" not in second_launch or
            f"stop: breakpoint pc=0x{callback:08x}" not in second_launch):
        raise RuntimeError("unsigned App callback failed after repeated Archive allocation")
    result.update({"original_smartpad_preserved": True,
                   "large_archive_transfer_preserved_image_bytes": True,
                   "image_holder_listed_in_directory": holder_listed,
                   "post_transfer_variable_listed_in_directory": pressure_variable_listed,
                   "baseline_transfer_variable_listed_in_directory": True,
                   "repeated_archive_allocations_listed": True,
                   "repeated_allocation_boot_registered_image": True,
                   "repeated_allocation_callback_reached": True,
                   "os_update_app_installed": False,
                   "secure_boot_signature_bypassed": False,
                   "hardware_verified": False,
                   "evidence_dir": str(output)})

    # A valid guest-created holder occupies the first target. The installer
    # must refuse it before writing either Archive record.
    occupied_flash = output / "preflight-occupied.flash"
    shutil.copyfile(holder_flash, occupied_flash)
    occupied_state = output / "preflight-occupied.state"
    occupied_screen = output / "preflight-occupied.png"
    run(output / "preflight-occupied-send.txt", str(sender), str(bundle),
        str(occupied_flash), str(program), "UNSIGNED", str(occupied_state))
    occupied_run = run(output / "preflight-occupied-run.txt", str(cli), "run",
                       str(bundle), "--flash-file", str(occupied_flash),
                       "--load-state", str(occupied_state), "--keys", KEYS,
                       "--max-cycles", "650000000", "--screenshot", str(occupied_screen))
    if ("resets: 0" not in occupied_run or
            hashlib.sha256(occupied_screen.read_bytes()).hexdigest() != PREFLIGHT_OCCUPIED_SHA256 or
            occupied_flash.read_bytes()[16 + 0x680000:16 + 0x1000000] !=
            holder_original[16 + 0x680000:16 + 0x1000000]):
        raise RuntimeError("installer did not refuse an occupied Archive target")

    # Change the expected OS instruction, not the signed guest flash, to test
    # the version guard without corrupting a firmware image.
    installer_text = installer.read_text(encoding="utf-8")
    if installer_text.count("0xf0002500") != 1:
        raise RuntimeError("installer OS fingerprint layout changed")
    wrong_source = output / "wrong-os.S"
    wrong_source.write_text(installer_text.replace("0xf0002500", "0xf0002501"),
                            encoding="utf-8")
    wrong_program = output / "wrong-os-build/WRONGOS.py"
    run(output / "preflight-wrong-os-build.txt", "python", str(ROOT / "tools/build.py"),
        str(wrong_source), "--output", str(wrong_program))
    wrong_flash = output / "preflight-wrong-os.flash"
    shutil.copyfile(source / "baseline.flash", wrong_flash)
    wrong_state = output / "preflight-wrong-os.state"
    wrong_screen = output / "preflight-wrong-os.png"
    run(output / "preflight-wrong-os-send.txt", str(sender), str(bundle),
        str(wrong_flash), str(wrong_program), "WRONGOS", str(wrong_state))
    wrong_run = run(output / "preflight-wrong-os-run.txt", str(cli), "run",
                    str(bundle), "--flash-file", str(wrong_flash),
                    "--load-state", str(wrong_state), "--keys", KEYS,
                    "--max-cycles", "650000000", "--screenshot", str(wrong_screen))
    if ("resets: 0" not in wrong_run or
            hashlib.sha256(wrong_screen.read_bytes()).hexdigest() != PREFLIGHT_WRONG_OS_SHA256 or
            wrong_flash.read_bytes()[16 + 0x680000:16 + 0x1000000] !=
            baseline[16 + 0x680000:16 + 0x1000000]):
        raise RuntimeError("installer did not refuse a mismatched OS fingerprint")
    result["preflight_occupied_archive_refused"] = True
    result["preflight_wrong_os_refused"] = True

    if args.installer_output:
        destination = args.installer_output.resolve()
        built = program.read_bytes()
        if destination.exists() and destination.read_bytes() != built:
            raise RuntimeError(f"refusing to overwrite a different installer: {destination}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        if not destination.exists():
            destination.write_bytes(built)
        result["installer_output"] = str(destination)
        result["installer_sha256"] = hashlib.sha256(built).hexdigest()
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
