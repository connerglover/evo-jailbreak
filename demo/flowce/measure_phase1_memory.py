"""Inventory emulator flash/SRAM changes for a validate_xip_phase1 run.

Zero bytes and erased sectors are observations, not allocatable capacity.
"""

from __future__ import annotations

import pathlib
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)

import argparse
import json
import re
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[2]
BUNDLE = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
CLI = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
SRAM_BASE = 0x20000000
SRAM_BYTES = 0x180000
FLASH_BYTES = 16 << 20
PAGE = 4096
STATES = ("listing", "install", "home", "smartpad", "cleanup", "cold")


def dump_ram(folder: pathlib.Path, label: str) -> bytes:
    flash = folder / ("cold.flash" if label == "cold" else "calc.flash")
    state = folder / f"{label}.state"
    dest = folder / f"{label}.ram"
    process = subprocess.Popen(
        [str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
         "--load-state", str(state), "--gdb", "0"],
        cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    try:
        assert process.stderr is not None
        first = process.stderr.readline()
        match = re.search(r"127\.0\.0\.1:(\d+)", first)
        if not match:
            raise RuntimeError(f"GDB server failed for {label}: {first}")
        subprocess.run(
            ["arm-none-eabi-gdb", "-q", "-batch",
             "-ex", f"target remote 127.0.0.1:{match[1]}",
             "-ex", f"dump binary memory {dest} 0x{SRAM_BASE:08x} "
                    f"0x{SRAM_BASE + SRAM_BYTES:08x}",
             "-ex", "detach"], cwd=ROOT, check=True, capture_output=True, text=True,
        )
    finally:
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
    data = dest.read_bytes()
    if len(data) != SRAM_BYTES:
        raise RuntimeError(f"short SRAM dump for {label}: {len(data)}")
    return data


def word(data: bytes, address: int) -> int:
    offset = address - SRAM_BASE
    return int.from_bytes(data[offset:offset + 4], "little")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence_dir", type=pathlib.Path)
    args = parser.parse_args()
    folder = args.evidence_dir.resolve()
    if not folder.is_dir() or not CLI.is_file():
        parser.error("requires a completed Phase 1 evidence folder and built evo-cli")
    code = (folder / "callback.bin").read_bytes()
    base = (folder / "base.flash").read_bytes()
    final = (folder / "calc.flash").read_bytes()
    if not base.startswith(b"EVOFLASH") or not final.startswith(b"EVOFLASH"):
        raise RuntimeError("unexpected saved flash format")
    old = base[16:16 + FLASH_BYTES]
    new = final[16:16 + FLASH_BYTES]
    if len(old) != FLASH_BYTES or len(new) != FLASH_BYTES:
        raise RuntimeError("short saved flash")
    code_address = new.find(code)
    if code_address < 0 or new.find(code, code_address + 1) >= 0:
        raise RuntimeError("archived code is absent or ambiguous")
    changed_sectors = [i for i in range(0, FLASH_BYTES, PAGE)
                       if old[i:i + PAGE] != new[i:i + PAGE]]
    spans: list[list[int]] = []
    for address in changed_sectors:
        if spans and spans[-1][1] == address:
            spans[-1][1] += PAGE
        else:
            spans.append([address, address + PAGE])
    dumps = {label: dump_ram(folder, label) for label in STATES}
    zero_page = bytes(PAGE)
    by_state = {}
    for label, data in dumps.items():
        by_state[label] = {
            "banks": [
                {
                    "nonzero_bytes": sum(value != 0 for value in data[start:start + 0x80000]),
                    "all_zero_pages": sum(
                        data[pos:pos + PAGE] == zero_page
                        for pos in range(start, start + 0x80000, PAGE)
                    ),
                }
                for start in (0, 0x80000, 0x100000)
            ],
            "archived_image_present_in_sram": code in data,
            "smartpad_slot": f"0x{word(data, 0x200A75E0):08x}",
            "event_pointer": f"0x{word(data, 0x2009C7AC):08x}",
            "marker": word(data, 0x2009C798),
        }
    changes = {}
    for before, after in (("listing", "install"), ("install", "home"),
                          ("home", "smartpad"), ("smartpad", "cleanup")):
        a, b = dumps[before], dumps[after]
        changes[f"{before}_to_{after}"] = {
            "changed_bytes": sum(x != y for x, y in zip(a, b)),
            "changed_pages": sum(a[i:i + PAGE] != b[i:i + PAGE]
                                 for i in range(0, SRAM_BYTES, PAGE)),
        }
    report = {
        "note": "Zeroed SRAM and erased flash are not a free-memory allocation API.",
        "sram_bytes": SRAM_BYTES,
        "flash_bytes": FLASH_BYTES,
        "archived_code_bytes": len(code),
        "archived_code_address": f"0x{code_address:08x}",
        "flash_changed_4k_sectors": len(changed_sectors),
        "flash_changed_spans": [[f"0x{start:08x}", f"0x{end:08x}"]
                                for start, end in spans],
        "states": by_state,
        "ram_changes": changes,
    }
    destination = folder / "ram-inventory.json"
    destination.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {destination}")
    print(f"{len(code)} archived bytes at 0x{code_address:08x}; "
          f"{len(changed_sectors)} changed flash sectors; "
          f"SRAM {SRAM_BYTES} bytes dumped per state")


if __name__ == "__main__":
    main()
