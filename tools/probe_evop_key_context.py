"""Read the interpreter guard and App event frame from a saved emulator state."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import socket
import subprocess

from audit_launcher_registry import ROOT, audit
from trace_boot_validation import rsp_packet


ADDRESSES = ((0x2009A9AC, 64), (0x2009C950, 4), (0x20161000, 4))


def read_context(cli: Path, bundle: Path, flash: Path, state: Path) -> dict[str, str]:
    process = subprocess.Popen(
        [str(cli), "run", str(bundle), "--flash-file", str(flash.resolve()),
         "--load-state", str(state.resolve()), "--gdb", "0"], cwd=ROOT,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert process.stderr is not None
        line = process.stderr.readline()
        match = re.search(r"127\.0\.0\.1:(\d+)", line)
        if not match:
            raise RuntimeError(f"GDB startup failed: {line}")
        with socket.create_connection(("127.0.0.1", int(match.group(1))), timeout=10) as sock:
            sock.settimeout(10)
            blocks = {f"0x{address:08x}": rsp_packet(sock, f"m{address:08x},{length:x}")
                      for address, length in ADDRESSES}
            rsp_packet(sock, "D")
        process.wait(timeout=5)
        return blocks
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
    print(json.dumps(read_context(cli, bundle, args.flash, args.state), indent=2))


if __name__ == "__main__":
    main()
