"""Check short GB1 stages refuse mismatched physical-order emulator layouts."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT, audit
from build_gc_boot_record import build as build_record
from validate_gc_fix14_guards import trial
from validate_archive_wrap import KEYS, run
from validate_layout_app_installer import INSTALL_SHA256, screenshot_matches


START = 0x00FBE8BC


def main() -> None:
    output = Path(tempfile.mkdtemp(prefix="gc-home-fix15-small-guards-",
                                    dir=ROOT / ".build"))
    original = ROOT / ".build/gc-fix14-q4ma8xm4/working.flash"
    data, _, _ = build_record(output / "record", runner=True, restore_15=True)
    data = bytearray(data)
    data[20:28] = b"GCFIXB\0\0"
    ready = bytearray(original.read_bytes())
    if ready[16 + START:16 + START + 4096] != b"\xff" * 4096:
        raise RuntimeError("baseline target differs")
    ready[16 + START:16 + START + 1024] = data[:1024]
    occupied = bytearray(ready)
    occupied[16 + START + 1024] = 0
    changed_old = bytearray(ready)
    changed_old[16 + 0x00FBF8E8 + 3000] ^= 1
    completed = bytearray(ready)
    completed[16 + START + 1024:16 + START + 1280] = data[1024:1280]
    stages = ROOT / "deliver/GcHomeFix15Small"
    cases = {
        "gb1b_before_gb1a": (bytes(ready), "GB1B"),
        "gb1a_occupied_target": (bytes(occupied), "GB1A"),
        "gb1a_old_record_changed": (bytes(changed_old), "GB1A"),
        "gb1a_already_complete": (bytes(completed), "GB1A"),
    }
    results = {label: trial(output, label, image, stage, stages)
               for label, (image, stage) in cases.items()}
    # The Archive service writes whole words. A reset after a matching first
    # word must allow the guarded stage to finish its erased suffix.
    partial = bytearray(ready)
    partial[16 + START + 1024:16 + START + 1028] = data[1024:1028]
    flash = output / "gb1a_partial_prefix.flash"
    flash.write_bytes(partial)
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    sent = output / "gb1a_partial_prefix-sent.state"
    run(output / "gb1a_partial_prefix-send.txt", str(sender), str(bundle),
        str(flash), str(stages / "GB1A.py"), "INSTALL", str(sent))
    before = flash.read_bytes()
    if before[16 + 0x380000:16 + 0x1000000] != partial[16 + 0x380000:16 + 0x1000000]:
        raise RuntimeError("partial-prefix transfer changed flash")
    screen = output / "gb1a_partial_prefix.png"
    report = run(output / "gb1a_partial_prefix.txt", str(cli), "run",
                 str(bundle), "--flash-file", str(flash),
                 "--load-state", str(sent), "--keys", KEYS,
                 "--max-cycles", "650000000", "--screenshot", str(screen))
    after = flash.read_bytes()
    if ("resets: 0 " not in report or
            not screenshot_matches(screen, INSTALL_SHA256) or
            after[16 + START + 1024:16 + START + 1280] != data[1024:1280] or
            after[16 + 0x380000:16 + START + 1024] !=
            before[16 + 0x380000:16 + START + 1024] or
            after[16 + START + 1280:16 + 0x1000000] !=
            before[16 + START + 1280:16 + 0x1000000]):
        raise RuntimeError("partial-prefix GB1A resume failed")
    results["gb1a_partial_prefix"] = {"stage": "GB1A",
                                      "guest_resets": 0,
                                      "resumed_bytes": 252}
    result = {"cases": results, "evidence_dir": str(output),
              "scope": "disposable emulator flash only"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
