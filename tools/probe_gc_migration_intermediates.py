"""Check each host-modeled retirement step before guest GC, emulator only."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT, audit
from probe_gc_boot_app import BOOT_NAMES, fixture
from validate_archive_wrap import HOME_SHA256, run
from validate_unsigned_archive_app import launcher_pointer


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="gc-migration-intermediates-", dir=ROOT / ".build"))
    results = []
    for count in range(4):
        case = output / f"retired-{count}"
        case.mkdir()
        flash, manifest = fixture(case, retire=BOOT_NAMES[:count])
        state = case / "cold.state"
        screen = case / "cold.png"
        report = run(case / "cold.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--max-cycles", "700000000",
                     "--save-state", str(state), "--screenshot", str(screen))
        result = {"retired": manifest["retired_older_hooks"],
                  "report": report.strip(),
                  "home_sha256": hashlib.sha256(screen.read_bytes()).hexdigest()}
        if "resets: 0 " in report:
            result["launcher_slot0"] = f"0x{launcher_pointer(cli, bundle, flash, state):08x}"
        results.append(result)
    summary = {"cases": results, "scope": "host-retired synthetic emulator Archive only",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    expected_slots = ("0x20140600", "0x00fc15a8",
                      "0x20140600", "0x20140600")
    if any("resets: 0 " not in item["report"] or
           item.get("launcher_slot0") != expected or
           item["home_sha256"] != HOME_SHA256
           for item, expected in zip(results, expected_slots)):
        raise RuntimeError("one or more migration intermediate boots failed")


if __name__ == "__main__":
    main()
