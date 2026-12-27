"""Emulator debugger control for a relocated, chained SysTick vector.

Requires validate_boot_persistence.py evidence. GDB writes the vector table
and handler into disposable RAM; no guest installation or hardware test.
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
from build import compile_payload
from trace_boot_validation import rsp_packet
from validate_archive_wrap import HOME_SHA256, run


def connect(cli: Path, bundle: Path, flash: Path, state: Path,
            save: Path | None = None) -> tuple[subprocess.Popen[str], socket.socket]:
    command = [str(cli), "run", str(bundle), "--flash-file", str(flash),
               "--load-state", str(state), "--gdb", "0"]
    if save:
        command.extend(("--save-state", str(save)))
    process = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True)
    assert process.stderr is not None
    line = process.stderr.readline()
    match = re.search(r"127\.0\.0\.1:(\d+)", line)
    if not match:
        process.wait(timeout=5)
        raise RuntimeError(f"GDB startup failed: {line}")
    sock = socket.create_connection(("127.0.0.1", int(match.group(1))), timeout=10)
    sock.settimeout(10)
    return process, sock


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
        parser.error("input validator did not establish the boot entry")
    cli = target / "evo-cli.exe"
    if not cli.is_file():
        parser.error(f"missing emulator CLI: {cli}")
    output = Path(tempfile.mkdtemp(prefix="systick-chain-", dir=source))
    code, disassembly = compile_payload(ROOT / "payload/systick_chain.S", output / "build")
    (output / "disassembly.txt").write_text(disassembly, encoding="utf-8")
    if len(code) != 24 or code[16:20] != bytes.fromhex("11071000"):
        raise RuntimeError("unexpected chained handler layout")
    flash = output / "guest-index0.flash"
    shutil.copyfile(source / "slot0-check.flash", flash)
    patched = output / "patched.state"
    process, sock = connect(cli, bundle, flash, source / "slot0-valid.state", patched)
    try:
        with sock:
            if (rsp_packet(sock, "me000ed08,4") != "00041000"
                    or rsp_packet(sock, "m10043c,4") != "11071000"
                    or bytes.fromhex(rsp_packet(sock, "m20140000,400")) != bytes(0x400)):
                raise RuntimeError("unexpected vector or RAM state")
            for offset in range(0, 0x400, 0x100):
                data = rsp_packet(sock, f"m{0x100400 + offset:x},100")
                if rsp_packet(sock, f"M{0x20140000 + offset:x},100:{data}") != "OK":
                    raise RuntimeError("vector copy failed")
            for address, data in ((0x20140400, code),
                                  (0x2014003C, bytes.fromhex("01041420")),
                                  (0xE000ED08, bytes.fromhex("00001420"))):
                if rsp_packet(sock, f"M{address:x},{len(data):x}:{data.hex()}") != "OK":
                    raise RuntimeError(f"GDB write failed at {address:#x}")
            rsp_packet(sock, "D")
        if process.wait(timeout=5) or not patched.is_file():
            raise RuntimeError("patched state was not saved")
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
    home_state = output / "home.state"
    screen = output / "home.png"
    report = run(output / "home.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(patched),
                 "--max-cycles", "700000000", "--save-state", str(home_state),
                 "--screenshot", str(screen))
    if ("resets: 0" not in report or "stop: cycle-limit" not in report
            or hashlib.sha256(screen.read_bytes()).hexdigest() != HOME_SHA256):
        raise RuntimeError("chained SysTick did not reach stock Home")
    process, sock = connect(cli, bundle, flash, home_state)
    try:
        with sock:
            count = int.from_bytes(bytes.fromhex(rsp_packet(sock, "m20140500,4")), "little")
            vtor = rsp_packet(sock, "me000ed08,4")
            vector = rsp_packet(sock, "m2014003c,4")
            rsp_packet(sock, "D")
        process.wait(timeout=5)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
    if count < 100 or vtor != "00001420" or vector != "01041420":
        raise RuntimeError(f"SysTick chain was not retained: {count}, {vtor}, {vector}")
    result = {"systick_entries": count, "relocated_vtor": "0x20140000",
              "stock_home": True, "resets": 0, "guest_installed": False,
              "hardware_verified": False, "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
