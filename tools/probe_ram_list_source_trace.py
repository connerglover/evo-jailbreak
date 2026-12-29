"""Follow the source object that the OS later moves into the EVLST table slot."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from audit_launcher_registry import ROOT, audit
from probe_launcher_capacity import read_ram
from probe_ram_list_store_trace import watched


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace_dir", type=Path)
    parser.add_argument("--address", type=lambda value: int(value, 0),
                        default=0x20153f1c)
    args = parser.parse_args()
    output = args.trace_dir.resolve()
    flash = output / "working.flash"
    state = output / "meta-01.state"
    if not flash.is_file() or not state.is_file():
        parser.error("trace directory needs working.flash and meta-01.state")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    events = []
    metadata_word = None
    for index in range(48):
        destination = output / f"source-{args.address:08x}-{index:02d}.state"
        event = watched(cli, bundle, flash, state, destination, args.address)
        if event is None:
            break
        events.append(event)
        state = destination
        if event["pc"] == "0x0038ced0":
            data = read_ram(cli, bundle, flash, state,
                            {"metadata": (args.address, 4)})["metadata"]
            metadata_word = int.from_bytes(data, "little")
        if event["value"] == "0x00000611":
            break
    summary = {"address": f"0x{args.address:08x}", "events": events,
               "metadata_after_byte_writes":
                   f"0x{metadata_word:08x}" if metadata_word is not None else None,
               "source_list_metadata_seen": metadata_word == 0x611,
               "scope": "disposable stock emulator RAM; no calculator access",
               "evidence_dir": str(output)}
    (output / f"source-{args.address:08x}-summary.json").write_text(
        json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
