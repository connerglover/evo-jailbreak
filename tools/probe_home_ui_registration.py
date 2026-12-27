"""Prove the Home UI can dispatch a 17th tile to guest-installed App index 0.

Run validate_boot_persistence.py first and pass its evidence directory. This
probe uses GDB to edit RAM after Home initializes; it is a debugger control,
not a guest-reachable late hook or a signed-App bypass. Emulator only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import socket
import subprocess
import tempfile
from pathlib import Path

from audit_launcher_registry import ROOT, audit
from trace_boot_validation import rsp_packet, read_registers
from validate_archive_wrap import HOME_SHA256, run


def patch_ui(cli: Path, bundle: Path, flash: Path, before: Path, after: Path) -> None:
    process = subprocess.Popen(
        [str(cli), "run", str(bundle), "--flash-file", str(flash),
         "--load-state", str(before), "--gdb", "0", "--save-state", str(after)],
        cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert process.stderr is not None
        announcement = process.stderr.readline()
        match = re.search(r"127\.0\.0\.1:(\d+)", announcement)
        if not match:
            raise RuntimeError(f"GDB stub did not announce a port: {announcement}")
        with socket.create_connection(("127.0.0.1", int(match.group(1))), timeout=10) as sock:
            sock.settimeout(10)
            # Descriptors start four bytes after the table header. The 15th
            # stock descriptor is SmartPad; the 17th starts at 0x200a74d0.
            source = bytes.fromhex(rsp_packet(sock, "m200a74b0,10"))
            if source.hex() != "502f5500f80dd5e00100810005774d00":
                raise RuntimeError(f"unexpected SmartPad UI descriptor: {source.hex()}")
            if rsp_packet(sock, "m200a74f0,4") != "10000000":
                raise RuntimeError("Home descriptor count is not 16")
            target = bytearray(source)
            target[8:12] = bytes.fromhex("01000100")  # App event index 0.
            if (rsp_packet(sock, f"M200a74d0,10:{target.hex()}") != "OK"
                    or rsp_packet(sock, "M200a74f0,2:1100") != "OK"):
                raise RuntimeError("GDB refused Home UI control patch")
            if (rsp_packet(sock, "m200a74d0,10") != target.hex()
                    or rsp_packet(sock, "m200a74f0,4") != "11000000"):
                raise RuntimeError("Home UI control patch did not persist in RAM")
            rsp_packet(sock, "D")
        if process.wait(timeout=5) or not after.is_file():
            raise RuntimeError("GDB session did not save the patched state")
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence_dir", type=Path,
                        help="evidence_dir printed by validate_boot_persistence.py")
    parser.add_argument("--bundle", type=Path, default=ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--target", type=Path, default=ROOT.parent / "ti84evo-emu/target/release")
    args = parser.parse_args()
    source, bundle, target = args.evidence_dir.resolve(), args.bundle.resolve(), args.target.resolve()
    audit(bundle)
    summary = json.loads((source / "summary.json").read_text(encoding="utf-8"))
    if not summary.get("index0_valid_in_app_enumerator") or not summary.get("index0_ui_item_allocated"):
        parser.error("input validator did not establish the index-0 guest record")
    cli = target / "evo-cli.exe"
    if not cli.is_file():
        parser.error(f"missing emulator CLI: {cli}")
    output = Path(tempfile.mkdtemp(prefix="ui17-control-", dir=source))
    flash = output / "guest-index0.flash"
    shutil.copyfile(source / "slot0-guest.flash", flash)
    before = output / "before-ui.state"
    stop = run(output / "before-ui.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--break", "00486c32",
               "--max-cycles", "700000000", "--save-state", str(before))
    if "stop: breakpoint pc=0x00486c32" not in stop or "resets: 0" not in stop:
        raise RuntimeError("Home UI initialization breakpoint was not reached")
    patched = output / "patched-ui.state"
    patch_ui(cli, bundle, flash, before, patched)
    home_state = output / "home.state"
    home_screen = output / "home.png"
    home = run(output / "home.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--load-state", str(patched),
               "--max-cycles", "700000000", "--save-state", str(home_state),
               "--screenshot", str(home_screen))
    if ("resets: 0" not in home or "stop: cycle-limit" not in home
            or hashlib.sha256(home_screen.read_bytes()).hexdigest() != HOME_SHA256):
        raise RuntimeError("patched Home did not reach its initial screen")
    selection_flash = output / "selected.flash"
    shutil.copyfile(flash, selection_flash)
    selected_screen = output / "selected.png"
    selected = run(output / "selected.txt", str(cli), "run", str(bundle),
                   "--flash-file", str(selection_flash), "--load-state", str(home_state),
                   "--keys", "down down down down wait=300", "--max-cycles", "300000000",
                   "--screenshot", str(selected_screen))
    selected_hash = hashlib.sha256(selected_screen.read_bytes()).hexdigest()
    if "resets: 0" not in selected or selected_hash == HOME_SHA256:
        raise RuntimeError("the fifth-row tile was not selectable")
    launch_flash = output / "launch.flash"
    shutil.copyfile(flash, launch_flash)
    launch_state = output / "launch.state"
    launched = run(output / "launch.txt", str(cli), "run", str(bundle),
                   "--flash-file", str(launch_flash), "--load-state", str(home_state),
                   "--keys", "down down down down enter wait=300", "--break", "00ffff46",
                   "--max-cycles", "300000000", "--save-state", str(launch_state))
    if "stop: breakpoint pc=0x00ffff46" not in launched or "resets: 0" not in launched:
        raise RuntimeError("new tile did not reach the unsigned Archive callback")
    regs = read_registers(cli, bundle, launch_flash, launch_state, (15,))
    if regs[15] != 0x00FFFF46:
        raise RuntimeError(f"unexpected launch PC: {regs}")
    result = {"guest_archive_index0_record": True, "debugger_added_17th_tile": True,
              "fifth_row_selectable": True, "new_tile_reached_archive_callback": True,
              "hardware_verified": False, "guest_reachable_late_ui_patch": False,
              "genuine_unsigned_app_installed": False, "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
