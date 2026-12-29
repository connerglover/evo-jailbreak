"""Read core registers and stack from a saved emulator breakpoint state."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import socket
import struct
import subprocess

from audit_launcher_registry import ROOT, audit
from trace_boot_validation import rsp_packet


def read_saved(cli: Path, bundle: Path, flash: Path, state: Path) -> dict:
    process = subprocess.Popen(
        [str(cli), "run", str(bundle), "--flash-file", str(flash.resolve()),
         "--load-state", str(state.resolve()), "--gdb", "0"], cwd=ROOT,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert process.stderr is not None
        line = process.stderr.readline()
        match = re.search(r"127\.0\.0\.1:(\d+)", line)
        if not match:
            raise RuntimeError(f"emulator GDB startup failed: {line}")
        with socket.create_connection(("127.0.0.1", int(match.group(1))),
                                      timeout=10) as sock:
            sock.settimeout(10)
            raw = bytes.fromhex(rsp_packet(sock, "g"))
            if len(raw) < 68:
                raise RuntimeError(f"short GDB register packet: {len(raw)}")
            regs = struct.unpack_from("<17I", raw)
            stack = bytes.fromhex(rsp_packet(sock, f"m{regs[13]:08x},80"))
            rsp_packet(sock, "D")
        process.wait(timeout=5)
        return {"registers": {
            **{f"r{at}": f"0x{regs[at]:08x}" for at in range(13)},
            "sp": f"0x{regs[13]:08x}", "lr": f"0x{regs[14]:08x}",
            "pc": f"0x{regs[15]:08x}", "xpsr": f"0x{regs[16]:08x}"},
            "stack_words": [f"0x{value:08x}" for value in
                            struct.unpack("<32I", stack)]}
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
    print(json.dumps(read_saved(cli, bundle, args.flash, args.state), indent=2))


if __name__ == "__main__":
    main()
