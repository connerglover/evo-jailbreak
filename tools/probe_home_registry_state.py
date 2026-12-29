"""Read Home App counts and launcher pointers from a saved emulator state."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import socket
import subprocess

from audit_launcher_registry import ROOT, audit
from trace_boot_validation import rsp_packet


FIELDS = {
    "vtor": (0xE000ED08, 4),
    "source_count": (0x200A74F0, 2),
    "grid_count": (0x200E6508, 2),
    "grid_shape": (0x200E650C, 4),
    "evocolor_launcher": (0x200A75C0, 4),
    "smartpad_launcher": (0x200A75E0, 4),
    "icon_pointer": (0x20140630, 4),
    "home_record": (0x20140638, 4),
}


def read_state(cli: Path, bundle: Path, flash: Path, state: Path) -> dict:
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
            result = {}
            for name, (address, size) in FIELDS.items():
                raw = bytes.fromhex(rsp_packet(sock, f"m{address:08x},{size:x}"))
                result[name] = int.from_bytes(raw, "little")
            for name, address in (("source_tail_hex", 0x200A74A0),
                                  ("grid_tail_hex", 0x200E6450),
                                  ("smartpad_image_head_hex", 0x20150000),
                                  ("smartpad_callback_head_hex", 0x20150040)):
                result[name] = rsp_packet(sock, f"m{address:08x},40")
            rsp_packet(sock, "D")
        process.wait(timeout=5)
        return result
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("flash", type=Path)
    parser.add_argument("state", type=Path)
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    print(json.dumps(read_state(cli, bundle, args.flash.resolve(),
                                args.state.resolve()), indent=2))


if __name__ == "__main__":
    main()
