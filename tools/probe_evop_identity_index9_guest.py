"""Probe a second native App index in disposable, saved emulator RAM only."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import shutil
import socket
import subprocess
import tempfile
import zipfile

from PIL import Image

from audit_launcher_registry import BOUNDED_LOOKUPS, PACKAGE_TO_VMA, ROOT, audit, word
from probe_launcher_capacity import read_ram
from probe_apps_menu_regression import FIXED_APPS_LIST_SHA256, KEYS as APPS_KEYS
from trace_boot_validation import rsp_packet
from validate_archive_wrap import run
from validate_resident_stage_gc import active_hashes


FIXTURE = ROOT / ".build/evop-home18-persistent-z8rdqfcr"
FLASH_SHA256 = "8d5e2de66a4efa2b96fa9a486fd8d0ac6cee7b0d87b1faf0b8413d1f51f72bd0"
INDEX9_HOME_SHA256 = "821f436cced5dea589e468554f64147f3833be8d8d35e999e7fa1ae2c3cda237"
SECOND_EVENT = 0x200A74E8
SIGNED = slice(16 + 0x380000, 16 + 0x680000)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def patch_event(cli: Path, bundle: Path, flash: Path, state: Path,
                output: Path) -> None:
    process = subprocess.Popen(
        [str(cli), "run", str(bundle), "--flash-file", str(flash),
         "--load-state", str(state), "--gdb", "0", "--save-state", str(output)],
        cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert process.stderr is not None
        announcement = process.stderr.readline()
        match = re.search(r"127\.0\.0\.1:(\d+)", announcement)
        if not match:
            raise RuntimeError(f"emulator GDB startup failed: {announcement}")
        with socket.create_connection(("127.0.0.1", int(match.group(1))), timeout=10) as sock:
            sock.settimeout(10)
            read = lambda address, length: bytes.fromhex(
                rsp_packet(sock, f"m{address:08x},{length:x}"))
            if (read(0x200A74F0, 2) != b"\x12\0" or
                    read(0x200E6508, 2) != b"\x12\0" or
                    read(SECOND_EVENT - 16, 4) != b"\x01\0\x01\0" or
                    read(SECOND_EVENT, 4) != b"\x01\0\x01\0"):
                raise RuntimeError("18-tile index-0 alias fixture changed")
            new_event = bytes.fromhex("01009100")
            if rsp_packet(sock, f"M{SECOND_EVENT:08x},4:{new_event.hex()}") != "OK":
                raise RuntimeError("emulator rejected RAM-only index-9 event")
            if read(SECOND_EVENT, 4) != new_event:
                raise RuntimeError("index-9 event readback differs")
            rsp_packet(sock, "D")
        if process.wait(timeout=5) or not output.is_file():
            raise RuntimeError("emulator did not save patched RAM state")
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


def launch(output: Path, label: str, cli: Path, bundle: Path, flash: Path,
           state: Path) -> tuple[str, Path]:
    screen = output / f"{label}.png"
    report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(state),
                 "--keys", "enter wait=300", "--max-cycles", "400000000",
                 "--screenshot", str(screen),
                 "--save-state", str(output / f"{label}.state"))
    return report, screen


def main() -> dict:
    source = (FIXTURE / "working.flash").read_bytes()
    if sha(source) != FLASH_SHA256:
        raise RuntimeError("saved two-tile guest flash differs")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    firmware = audit(bundle)
    with zipfile.ZipFile(bundle) as archive:
        package = archive.read("TI84Evo_Package.84pk2")
    guards = (b"\x08\x28\x11\xd8", b"\x08\x28\x10\xd8", b"\x08\x28\x08\xd8")
    if any(package[address - PACKAGE_TO_VMA:address - PACKAGE_TO_VMA + 4] != guard
           for address, guard in zip(BOUNDED_LOOKUPS, guards)):
        raise RuntimeError("one of the three index-above-8 refusal branches changed")
    if package[0x3827A0 - PACKAGE_TO_VMA:0x3827A6 - PACKAGE_TO_VMA] != \
            bytes.fromhex("b9f1090f6ad0"):
        raise RuntimeError("Apps enumerator no longer stops at index 9")
    literal = bytes.fromhex("c0750a20")
    references = []
    cursor = 0
    while (cursor := package.find(literal, cursor)) >= 0:
        references.append(cursor + PACKAGE_TO_VMA)
        cursor += 4
    if references != [0x38289C, 0x39F570, 0x3A2F18, 0x44B68C]:
        raise RuntimeError("launcher-table literal reference set changed")
    if word(package, 0x0054FDC8 + 0x20) != 0:
        raise RuntimeError("Archive App type initializer changed")
    output = Path(tempfile.mkdtemp(prefix="evop-identity-index9-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(FIXTURE / "working.flash", flash)
    state = FIXTURE / "cold-after-reset-icon-second.state"
    before = read_ram(cli, bundle, flash, state,
                      {"launchers": (0x200A75C0, 36), "event": (SECOND_EVENT, 4)})
    if (before["event"] != b"\x01\0\x01\0" or
            not all(before["launchers"][i:i + 4] != b"\0" * 4
                    for i in range(0, 36, 4))):
        raise RuntimeError("bounded launcher indices are not all occupied")
    baseline_report, baseline_screen = launch(output, "index0", cli, bundle, flash, state)
    if ("resets: 0 " not in baseline_report or
            Image.open(baseline_screen).convert("RGB").getpixel((10, 10)) != (0, 255, 0)):
        raise RuntimeError("index-0 second-tile baseline did not launch GreenPanel")
    patched = output / "index9.state"
    patch_event(cli, bundle, flash, state, patched)
    test_report, test_screen = launch(output, "index9", cli, bundle, flash, patched)
    image = Image.open(test_screen).convert("RGB")
    if ("resets: 0 " not in test_report or
            image.getpixel((10, 10)) == (0, 255, 0) or
            sha(test_screen.read_bytes()) != INDEX9_HOME_SHA256):
        raise RuntimeError("index 9 did not remain on Home without a reset")
    apps_screen = output / "index9-apps-list.png"
    apps_report = run(output / "index9-apps-list.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state", str(patched),
                      "--keys", APPS_KEYS, "--max-cycles", "2200000000",
                      "--screenshot", str(apps_screen))
    if ("resets: 0 " not in apps_report or
            sha(apps_screen.read_bytes()) != FIXED_APPS_LIST_SHA256):
        raise RuntimeError("index-9 descriptor changed the one-identity Apps list")
    after = flash.read_bytes()
    if (active_hashes(after) != active_hashes(source) or after[SIGNED] != source[SIGNED]):
        raise RuntimeError("RAM-only index-9 probe changed Archive or signed images")
    return {"firmware": firmware["os_version"], "bounded_indices": list(range(9)),
            "launcher_table_literal_references": [hex(address) for address in references],
            "app_archive_type_initializer_null": True,
            "baseline_greenpanel": True,
            "index9_remained_on_home_without_reset": True,
            "index9_screen_sha256": sha(test_screen.read_bytes()),
            "apps_list_unchanged_one_evo_identity": True,
            "apps_list_screen_sha256": sha(apps_screen.read_bytes()),
            "archive_and_signed_unchanged": True,
            "scope": "disposable emulator RAM-only App-event probe; no physical builder",
            "evidence_dir": str(output)}


if __name__ == "__main__":
    result = main()
    print(json.dumps(result, indent=2))
