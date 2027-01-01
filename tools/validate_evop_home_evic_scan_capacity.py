"""Emulator control for EVIC Home art beyond the former 64-record scan limit.

The input is a completed validate_evop_home_runtime_guest.py output directory.
All extra records are host-seeded on a disposable flash copy.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries, python_source
from archive_python_record import encode
from audit_launcher_registry import ROOT, audit
from evop_home_evic import convert
from probe_launcher_capacity import read_ram
from validate_evop_home18_evic_guest import check_art, sha
from validate_evop_home18_persistent_guest import assert_home, guest_run
from validate_combined_journal_two_stage_resume_guest import SIGNED


def carrier_name(index: int) -> str:
    return "CAP" + chr(65 + index // 26) + chr(65 + index % 26)


def expanded(source: bytes, count: int = 66) -> bytes:
    image = bytearray(source)
    rows = entries(source)
    free = rows[-1].data - 44
    if len(rows) >= count:
        raise RuntimeError("source already exceeds capacity case")
    for index in range(count - len(rows)):
        name = carrier_name(index)
        if any(row.name == name for row in rows):
            raise RuntimeError("capacity record name already used")
        for pad in range(4):
            try:
                data, header = encode(name, b"# capacity fixture\n" + b"#" * pad)
                break
            except RuntimeError:
                continue
        else:
            raise RuntimeError("capacity record alignment differs")
        start = free - len(data)
        if start < 0x680000 or image[16 + start:16 + free + 44] != b"\xff" * (len(data) + 44):
            raise RuntimeError("capacity record span is occupied")
        image[16 + start:16 + free + 44] = data + header
        free = start - 44
    if len(entries(image)) != count or image[SIGNED] != source[SIGNED]:
        raise RuntimeError("capacity fixture did not preserve signed flash")
    return bytes(image)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    args = parser.parse_args()
    fixture = args.fixture.resolve()
    source = (fixture / "working.flash").read_bytes()
    icon_rows = [row for row in entries(source) if row.status == 255 and
                 row.name in ("CTICON", "GPICON")]
    if len(icon_rows) != 2:
        raise RuntimeError("source lacks the two active EVIC records")
    assets = tuple(convert(python_source(source, next(
        row for row in icon_rows if row.name == name)))[:2]
        for name in ("CTICON", "GPICON"))
    output = Path(tempfile.mkdtemp(prefix="evop-evic-scan-capacity-", dir=ROOT / ".build"))
    flash = output / "expanded.flash"
    flash.write_bytes(expanded(source))
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    home, _ = guest_run(output, "cold", cli, bundle, flash)
    assert_home(cli, bundle, flash, home)
    screens = check_art(output, "capacity", cli, bundle, flash, home, 0, assets)
    ram = read_ram(cli, bundle, flash, home,
                   {"decoded_first": (0x20165000, 8),
                    "decoded_second": (0x20165800, 8)})
    if any(value != b"\x02\0\x40\0\x40\0\0\0" for value in ram.values()):
        raise RuntimeError("guest EVIC decoder did not scan through the erased sentinel")
    after = flash.read_bytes()
    if (after[16 + 0x680000:16 + 0x1000000] !=
            expanded(source)[16 + 0x680000:16 + 0x1000000]):
        raise RuntimeError("capacity boot changed Archive")
    if after[SIGNED] != source[SIGNED]:
        raise RuntimeError("capacity boot changed signed images")
    result = {"scope": "host-seeded 66-record EVIC Home emulator control",
              "source_records": len(entries(source)), "expanded_records": 66,
              "selected_idle_art": screens, "signed_unchanged": True,
              "archive_unchanged": True, "hardware": False,
              "output": str(output), "source_sha256": sha(source)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
