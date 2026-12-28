"""Read the nine launcher slots from an already saved emulator Home state.

This probe does not write guest flash or RAM. It verifies the live stock slots
against the pinned firmware audit and reports whether another free index exists.
"""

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


def read_ram(cli: Path, bundle: Path, flash: Path, state: Path,
             spans: dict[str, tuple[int, int]] | None = None) -> dict[str, bytes]:
    process = subprocess.Popen(
        [str(cli), "run", str(bundle), "--flash-file", str(flash),
         "--load-state", str(state), "--gdb", "0"], cwd=ROOT,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert process.stderr is not None
        line = process.stderr.readline()
        match = re.search(r"127\.0\.0\.1:(\d+)", line)
        if not match:
            raise RuntimeError(f"emulator GDB startup failed: {line}")
        with socket.create_connection(("127.0.0.1", int(match.group(1))), timeout=10) as sock:
            sock.settimeout(10)
            regions = spans or {"launchers": (0x200A75C0, 36),
                                "source_count": (0x200A74F0, 2),
                                "grid_count": (0x200E6508, 2),
                                "extra_source": (0x200A74D0, 32),
                                "extra_grid": (0x200E6480, 32)}
            result = {name: bytes.fromhex(rsp_packet(sock, f"m{start:08x},{size:x}"))
                      for name, (start, size) in regions.items()}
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
    parser.add_argument("--bundle", type=Path, default=ROOT /
                        "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--target", type=Path, default=ROOT.parent /
                        "ti84evo-emu/target/release")
    args = parser.parse_args()
    bundle, flash, state = args.bundle.resolve(), args.flash.resolve(), args.state.resolve()
    firmware = audit(bundle)
    cli = args.target.resolve() / "evo-cli.exe"
    if not (cli.is_file() and flash.is_file() and state.is_file()):
        parser.error("emulator CLI, flash, or saved state is missing")
    ram = read_ram(cli, bundle, flash, state)
    slots = struct.unpack("<9I", ram["launchers"])
    expected_stock = {record["index"]: int(record["record"], 16)
                      for record in firmware["records"]}
    if any(slots[index] != pointer for index, pointer in expected_stock.items()):
        raise RuntimeError("live signed App slots differ from the firmware audit")
    result = {
        "os_version": firmware["os_version"],
        "bounded_launcher_indices": list(range(9)),
        "launchers": [{"index": index, "record_vma": f"0x{pointer:08x}",
                       "name": next((record["name"] for record in firmware["records"]
                                     if record["index"] == index), "extra")}
                      for index, pointer in enumerate(slots)],
        "unused_bounded_slots": [index for index, pointer in enumerate(slots) if pointer == 0],
        "source_count": struct.unpack("<H", ram["source_count"])[0],
        "grid_count": struct.unpack("<H", ram["grid_count"])[0],
        "extra_source_bytes_zero": not any(ram["extra_source"]),
        "extra_grid_bytes_zero": not any(ram["extra_grid"]),
        "scope": "read-only saved emulator state; physical RAM not inspected",
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
