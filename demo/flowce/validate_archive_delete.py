"""Test OS Archive deletion against a copy of a session transport test flash.

Usage: python demo/flowce/validate_archive_delete.py .build/flowce/session-archive-XXXX
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import shutil
import sys
import tempfile

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)

import cbor2
from PIL import Image, ImageChops

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from demo.flowce.validate_session_archive import BUNDLE, DEMO, EMU, ROOT, KEYS, run
sys.path.insert(0, str(ROOT / "tools"))
from validate_launcher_hook import check_firmware


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session_evidence_dir", type=pathlib.Path)
    args = parser.parse_args()
    check_firmware(BUNDLE)
    original = args.session_evidence_dir.resolve() / "calc.flash"
    summary = json.loads((original.parent / "summary.json").read_text(encoding="utf-8"))
    if not summary.get("native_fresh_boot_read") or not original.is_file():
        raise RuntimeError("first run validate_session_archive.py and pass its evidence_dir")
    before = original.read_bytes()
    if before.count(b"FEVS") != 1:
        raise RuntimeError("expected one scratch session carrier in source flash")
    out = pathlib.Path(tempfile.mkdtemp(prefix="archive-delete-", dir=ROOT / ".build/flowce"))
    flash = out / "calc.flash"
    shutil.copyfile(original, flash)
    program = out / "SESDEL.py"
    run([sys.executable, "tools/build.py", str(DEMO / "probe_archive_delete.S"),
         "--output", str(program)], ROOT)
    sender = str(EMU / "target/release/evo-jailbreak.exe")
    cli = str(EMU / "target/release/evo-cli.exe")
    run([sender, str(BUNDLE), str(flash), str(program), "SESDEL",
         str(out / "sent.state")], ROOT)
    log = run([cli, "run", str(BUNDLE), "--flash-file", str(flash),
               "--load-state", str(out / "sent.state"), "--keys", KEYS,
               "--trace-range", "0044bc9e..0044bce0",
               "--screenshot", str(out / "deleted.png"),
               "--save-state", str(out / "deleted.state"),
               "--max-cycles", "2000000000"], ROOT)
    (out / "native-trace.txt").write_text(log, encoding="utf-8")
    if not re.search(r"resets: 0 \(system resets", log) or log.count("N 0044bcd0:") != 1:
        raise RuntimeError("Archive delete wrapper was not entered once without reset")
    with Image.open(out / "deleted.png") as actual, Image.open(DEMO / "evidence/archive-delete-native.png") as expected:
        if actual.size != expected.size or ImageChops.difference(actual.convert("RGB"), expected.convert("RGB")).getbbox():
            raise RuntimeError("native delete result screen differed from verified NATIVE 1")
    run([cli, "run", str(BUNDLE), "--flash-file", str(flash),
         "--usb-get", "hh01/inf/res?name=directory&gotohome=1",
         "--usb-out", str(out / "fresh-directory.cbor")], ROOT)
    entries = cbor2.loads((out / "fresh-directory.cbor").read_bytes())["data"]
    if any(item.get("dispName") == b"FESESS0" for item in entries):
        raise RuntimeError("deleted session carrier still listed after fresh boot")
    if original.read_bytes() != before:
        raise RuntimeError("source flash changed; test must remain isolated")
    report = {"os_version": "7.1.0.4421", "diagnostic_only": True,
              "native_delete_service_calls": 1, "native_return": 1,
              "fresh_boot_carrier_absent": True, "source_flash_unchanged": True,
              "guest_resets": 0, "replacement_protocol": False,
              "physical_hardware": "untested", "evidence_dir": str(out)}
    (out / "summary.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
