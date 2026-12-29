"""Trace OS writes that turn a stock Python store_list call into a RAM list."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from validate_archive_wrap import KEYS, run


EVENT = re.compile(r"watchpoint pc=0x([0-9a-f]+).*addr=0x([0-9a-f]+).*value=0x([0-9a-f]+)")


def watched(cli: Path, bundle: Path, flash: Path, state: Path, output: Path,
            address: int, keys: str = "") -> dict | None:
    command = [str(cli), "run", str(bundle), "--flash-file", str(flash),
               "--load-state", str(state), "--max-cycles", "800000000",
               "--watch-write", f"0x{address:08x}", "--save-state", str(output)]
    if keys:
        command.extend(("--keys", keys))
    report = run(output.with_suffix(".txt"), *command)
    if "resets: 0 " not in report:
        raise RuntimeError("guest reset during RAM list write trace")
    match = EVENT.search(report)
    if not match:
        return None
    pc, target, value = (int(item, 16) for item in match.groups())
    return {"pc": f"0x{pc:08x}", "address": f"0x{target:08x}",
            "value": f"0x{value:08x}", "state": str(output)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path,
                        help="output directory from probe_ram_list_layout.py")
    args = parser.parse_args()
    source = args.source.resolve()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    original = source / "working.flash"
    first_state = source / "program.state"
    if not original.is_file() or not first_state.is_file():
        parser.error("source needs working.flash and program.state")
    output = Path(tempfile.mkdtemp(prefix="ram-list-store-trace-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(original, flash)
    before = flash.read_bytes()
    first = watched(cli, bundle, flash, first_state, output / "slot.state",
                    0x2017d124, KEYS)
    if first is None or first["address"] != "0x2017d124":
        raise RuntimeError("stock list insertion did not reach expected table slot")
    meta_address = int(first["value"], 16)
    if not 0x20100000 <= meta_address < 0x20180000:
        raise RuntimeError("list metadata pointer is outside RAM")
    events = [first]
    state = output / "slot.state"
    for index in range(32):
        destination = output / f"meta-{index:02d}.state"
        event = watched(cli, bundle, flash, state, destination, meta_address)
        if event is None:
            break
        events.append(event)
        state = destination
        if event["value"] == "0x00000611":
            break
    after = flash.read_bytes()
    summary = {"meta_address": f"0x{meta_address:08x}", "events": events,
               "final_list_metadata_seen": events[-1]["value"] == "0x00000611",
               "archive_unchanged": after[16 + 0x680000:] == before[16 + 0x680000:],
               "signed_images_unchanged":
                   after[16 + 0x380000:16 + 0x680000] ==
                   before[16 + 0x380000:16 + 0x680000],
               "scope": "disposable stock emulator RAM; no calculator access",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
