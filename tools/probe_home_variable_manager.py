"""Check whether DYCTRL's live variable handle exists before Home navigation."""

from __future__ import annotations

import json
from pathlib import Path
import struct

from audit_launcher_registry import ROOT, audit
from probe_launcher_capacity import read_ram


FIXTURE = ROOT / ".build/late-home-restore-0zjmbgcx"
BASE = 0x200f0000
SIZE = 0x90000
CHUNK = 0x800
NAME = struct.pack("<4I", 0xe818e803, 0xe813e802, 0xe80be811, 0)


def inspect(label: str) -> dict:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    flash = FIXTURE / ("control.flash" if label == "first_home" else "working.flash")
    state = FIXTURE / ("control.state" if label == "first_home" else "boot.state")
    chunks = read_ram(cli, bundle, flash, state,
                      {str(i): (BASE + i * CHUNK, CHUNK)
                       for i in range(SIZE // CHUNK)})
    ram = b"".join(chunks[str(i)] for i in range(SIZE // CHUNK))
    metadata = []
    for offset in range(0, len(ram) - 40, 4):
        if (ram[offset:offset + 8] == struct.pack("<2I", 0x1111, 1) and
                ram[offset + 24:offset + 40] == NAME):
            metadata.append(BASE + offset)
    handles = {f"0x{meta:08x}": [f"0x{BASE + at:08x}"
                                  for at in range(0, len(ram) - 8, 4)
                                  if struct.unpack_from("<I", ram, at)[0] == meta and
                                  BASE <= struct.unpack_from("<I", ram, at + 4)[0] < BASE + SIZE]
               for meta in metadata}
    return {"metadata": [f"0x{at:08x}" for at in metadata],
            "handles": handles}


def main() -> None:
    audit(ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    result = {label: inspect(label) for label in ("first_home", "fifth_row")}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
