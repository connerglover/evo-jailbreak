"""Run one guest GC on installed emulator flash without an EVOP carrier."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from probe_gc_boot_app import active_payloads
from probe_current_icon_gc import records
from probe_evop_runner import boot
from validate_archive_wrap import run
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installed_flash", type=Path)
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="post-gc-fixture-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(args.installed_flash.resolve(), flash)
    original = flash.read_bytes()
    home = boot(output, "home", cli, bundle, flash)
    menu_screen = output / "menu.png"
    menu = run(output / "menu.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--load-state", str(home),
               "--keys", "2nd 0 " + "down " * 94 + "enter enter wait=300",
               "--max-cycles", "2400000000", "--save-state",
               str(output / "menu.state"), "--screenshot", str(menu_screen))
    if ("resets: 0 " not in menu or
            hashlib.sha256(menu_screen.read_bytes()).hexdigest() != GC_MENU_SHA256):
        raise RuntimeError("GC confirmation screen was not reached")
    done_screen = output / "done.png"
    done = run(output / "done.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--load-state", str(output / "menu.state"),
               "--keys", "down enter wait=1000", "--max-cycles", "1000000000",
               "--save-state", str(output / "done.state"),
               "--screenshot", str(done_screen))
    compacted = flash.read_bytes()
    if ("resets: 0 " not in done or
            hashlib.sha256(done_screen.read_bytes()).hexdigest() != GC_DONE_SHA256 or
            active_payloads(compacted) != active_payloads(original) or
            compacted[16 + 0x380000:16 + 0x680000] !=
            original[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("guest GC changed active payloads or signed images")
    inventory = records(compacted)
    free = min(record["data"] - 44 for record in inventory.values())
    result = {"record_count": sum(active_payloads(compacted).values()),
              "next_header": free,
              "next_header_hex": f"0x{free:08x}",
              "relevant_records": {name: inventory[name] for name in
                                   ("APPIMG", "EVCAPP", "ICOAPP", "GCBOOT")},
              "scope": "emulator guest GC from supplied flash; no hardware",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
