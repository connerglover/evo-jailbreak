"""Read the OS RAM object table in a saved stock emulator state."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct

from audit_launcher_registry import ROOT, audit
from probe_evop_ram_variable import BASE, SIZE, read_region
from probe_launcher_capacity import read_ram


def word(data: bytes, address: int) -> int:
    offset = address - BASE
    if not 0 <= offset <= len(data) - 4:
        return 0
    return struct.unpack_from("<I", data, offset)[0]


def name_at(data: bytes, address: int) -> str | None:
    result = ""
    list_prefix = False
    for index in range(8):
        offset = address - BASE + 24 + index * 2
        if not 0 <= offset <= len(data) - 2:
            return None
        token = struct.unpack_from("<H", data, offset)[0]
        if index == 0 and token == 0xe836:
            list_prefix = True
            continue
        if not token:
            return result or None
        if 0xe800 <= token <= 0xe819:
            result += chr(ord("A") + token - 0xe800)
        elif (index or list_prefix) and 0xe401 <= token <= 0xe40a:
            result += chr(ord("0") + token - 0xe401)
        elif (index or list_prefix) and token == 0xe400:
            result += "_"
        else:
            return None
    return result


def analyze(flash: Path, state: Path) -> dict:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    pointers = read_ram(cli, bundle, flash, state,
                        {"manager_pointer": (0x00392aa0, 4)})
    manager_address = struct.unpack("<I", pointers["manager_pointer"])[0]
    if not 0x20000000 <= manager_address < 0x20180000:
        raise RuntimeError("OS manager pointer is outside RAM")
    header = read_ram(cli, bundle, flash, state,
                      {"manager": (manager_address, 64)})["manager"]
    manager = struct.unpack("<16I", header)
    start, end = manager[12], manager[11]
    if (start < BASE or end > BASE + SIZE or start >= end or
            (end - start) % 4 or end - start > 0x1000):
        raise RuntimeError("OS RAM object table bounds differ")
    ram = read_region(flash, state)
    rows = []
    for slot in range(start, end, 4):
        candidate = word(ram, slot)
        kind = word(ram, candidate)
        if kind not in (0x1111, 0x611):
            continue
        name = name_at(ram, candidate)
        if name:
            rows.append({"name": name, "slot": f"0x{slot:08x}",
                         "object": f"0x{candidate:08x}",
                         "kind_word": f"0x{kind:08x}",
                         "preceding_slot_value": f"0x{word(ram, slot - 4):08x}",
                         "words": [f"0x{word(ram, candidate + 4 * i):08x}"
                                   for i in range(12)]})
    return {"manager": f"0x{manager_address:08x}",
            "table_start": f"0x{start:08x}", "table_end": f"0x{end:08x}",
            "named_objects": rows, "scope": "saved stock emulator state; read only"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("flash", type=Path)
    parser.add_argument("state", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = json.dumps(analyze(args.flash.resolve(), args.state.resolve()), indent=2)
    if args.output:
        args.output.write_text(result + "\n", encoding="utf-8")
    print(result)


if __name__ == "__main__":
    main()
