"""RAM-only control: reuse the occupied SmartPad launcher for index-0 App.

This does not install an App identity. It checks the concrete cost of treating
one occupied launcher slot as available in the pinned OS 7.1 emulator.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import shutil
import socket
import subprocess
import tempfile

from PIL import Image

from audit_launcher_registry import ROOT, audit
from probe_launcher_capacity import read_ram
from probe_apps_menu_regression import FIXED_APPS_LIST_SHA256, KEYS as APPS_KEYS
from trace_boot_validation import rsp_packet
from validate_archive_wrap import run
from validate_unsigned_archive_app import SMARTPAD_OPEN_SHA256


FIXTURE = ROOT / ".build/evop-home18-persistent-z8rdqfcr"
FLASH_SHA256 = "8d5e2de66a4efa2b96fa9a486fd8d0ac6cee7b0d87b1faf0b8413d1f51f72bd0"
TABLE = 0x200A75C0
SLOT8 = TABLE + 8 * 4


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def patch_slot(cli: Path, bundle: Path, flash: Path, before: Path, after: Path,
               expected: bytes, replacement: bytes) -> None:
    process = subprocess.Popen(
        [str(cli), "run", str(bundle), "--flash-file", str(flash),
         "--load-state", str(before), "--gdb", "0", "--save-state", str(after)],
        cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert process.stderr is not None
        announcement = process.stderr.readline()
        match = re.search(r"127\.0\.0\.1:(\d+)", announcement)
        if not match:
            raise RuntimeError(f"GDB port unavailable: {announcement}")
        with socket.create_connection(("127.0.0.1", int(match.group(1))), timeout=10) as sock:
            sock.settimeout(10)
            read = lambda address, length: bytes.fromhex(
                rsp_packet(sock, f"m{address:08x},{length:x}"))
            if read(SLOT8, 4) != expected or read(TABLE, 4) != replacement:
                raise RuntimeError("launcher source slots changed")
            if rsp_packet(sock, f"M{SLOT8:08x},4:{replacement.hex()}") != "OK":
                raise RuntimeError("GDB refused the RAM-only slot write")
            if read(SLOT8, 4) != replacement:
                raise RuntimeError("RAM slot readback differs")
            rsp_packet(sock, "D")
        if process.wait(timeout=5) or not after.exists():
            raise RuntimeError("GDB did not save the patched state")
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


def screen(output: Path, label: str, cli: Path, bundle: Path, flash: Path,
           state: Path, keys: str, *, cycles: int = 650000000) -> tuple[str, str]:
    target = output / f"{label}.png"
    report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(state),
                 "--keys", keys, "--max-cycles", str(cycles),
                 "--screenshot", str(target))
    if "resets: 0 " not in report:
        raise RuntimeError(f"{label}: guest reset")
    return sha(target.read_bytes()), report


def main() -> dict:
    source = (FIXTURE / "working.flash").read_bytes()
    if sha(source) != FLASH_SHA256:
        raise RuntimeError("pinned two-tile guest flash changed")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    firmware = audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-slot8-displacement-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(FIXTURE / "working.flash", flash)
    state = FIXTURE / "cold-after-reset.state"
    slots = read_ram(cli, bundle, flash, state, {"launchers": (TABLE, 36)})["launchers"]
    slot0, slot8 = slots[:4], slots[32:36]
    if (slot0 == slot8 or slot0 == b"\0" * 4 or
            int.from_bytes(slot8, "little") != 0x20150040 or
            firmware["records"][7]["name"] != "SmartPad"):
        raise RuntimeError("SmartPad slot or unsigned launcher differs")
    # Start at Calculator and select SmartPad in the fourth row. The same
    # key path is used in both states.
    keys = "down down down right right enter wait=500"
    before_launch, _ = screen(output, "smartpad-original", cli, bundle, flash, state, keys)
    apps_state = FIXTURE / "cold-after-reset-icon-second.state"
    before_apps, _ = screen(output, "apps-original", cli, bundle, flash,
                            apps_state, APPS_KEYS, cycles=2200000000)
    patched = output / "displaced.state"
    patch_slot(cli, bundle, flash, state, patched, slot8, slot0)
    after_slots = read_ram(cli, bundle, flash, patched,
                           {"launchers": (TABLE, 36)})["launchers"]
    if after_slots != slots[:32] + slot0:
        raise RuntimeError("other launcher entries changed")
    after_launch, _ = screen(output, "smartpad-displaced", cli, bundle, flash, patched, keys)
    patched_apps = output / "displaced-apps.state"
    patch_slot(cli, bundle, flash, apps_state, patched_apps, slot8, slot0)
    after_apps, _ = screen(output, "apps-displaced", cli, bundle, flash,
                           patched_apps, APPS_KEYS, cycles=2200000000)
    if before_launch != SMARTPAD_OPEN_SHA256 or before_launch == after_launch:
        raise RuntimeError("SmartPad did not launch before occupied-slot replacement")
    if Image.open(output / "smartpad-displaced.png").convert("RGB").getpixel((10, 10)) != (0, 0, 165):
        raise RuntimeError("occupied-slot replacement did not reach the EVOP menu")
    if before_apps != FIXED_APPS_LIST_SHA256 or after_apps != before_apps:
        raise RuntimeError("occupied-slot control changed Apps-list screenshot")
    if flash.read_bytes() != source:
        raise RuntimeError("RAM-only control changed flash")
    result = {"os": firmware["os_version"], "scope": "disposable RAM-only occupied-slot control",
              "slot": 8, "stock_identity": "SmartPad", "original_pointer": hex(int.from_bytes(slot8, "little")),
              "replacement_pointer": hex(int.from_bytes(slot0, "little")),
              "smartpad_original_screen_sha256": before_launch,
              "smartpad_displaced_screen_sha256": after_launch,
              "apps_original_screen_sha256": before_apps,
              "apps_displaced_screen_sha256": after_apps,
              "other_launcher_slots_unchanged": True, "all_flash_unchanged": True,
              "output": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    main()
