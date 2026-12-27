"""Check whether a guest-delivered archived Python object executes on cold boot."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from audit_launcher_registry import ROOT, audit


MARKER = b"EVO_ARCHIVE_BOOT_MARKER_20261226"
HOME_SHA256 = "a9e46fe62a7024878c4efe26ccd08f247e0ab0c06e2983e6d41504fce91b8e44"


def run(output: Path, *command: str) -> str:
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=120)
    report = result.stdout + result.stderr
    output.write_text(report, encoding="utf-8")
    if result.returncode:
        raise RuntimeError(f"{command[0]} exited {result.returncode}: {report[-500:]}")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, default=ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--target", type=Path, default=ROOT.parent / "ti84evo-emu/target/release")
    args = parser.parse_args()
    bundle, target = args.bundle.resolve(), args.target.resolve()
    audit(bundle)
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    for binary in (cli, sender):
        if not binary.is_file():
            parser.error(f"build the emulator CLI and this crate first: {binary}")

    output_root = ROOT / ".build"
    output_root.mkdir(exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix="archive-boot-", dir=output_root))
    source = output / "BOOTMARK.py"
    source.write_bytes(b"# " + MARKER + b"\nwhile True:\n    pass\n")
    source_bytes = source.read_bytes()
    flash, sent = output / "calc.flash", output / "sent.state"
    run(output / "provision.txt", str(cli), "provision", str(bundle),
        "--flash-file", str(flash))
    run(output / "send.txt", str(sender), str(bundle), str(flash), str(source),
        "BOOTMARK", str(sent), "--archive")
    raw = flash.read_bytes()
    if raw[:8] != b"EVOFLASH" or raw.count(source_bytes) != 1:
        raise RuntimeError("guest transfer did not leave one Archive source")
    address = raw.find(source_bytes) - 16
    if not 0x00680000 <= address < 0x01000000 or address + len(source_bytes) > 0x01000000:
        raise RuntimeError(f"source is outside Archive: {address:#x}")

    cold_flash = output / "cold.flash"
    shutil.copyfile(flash, cold_flash)
    screenshot = output / "cold.png"
    cold = run(output / "cold.txt", str(cli), "run", str(bundle),
               "--flash-file", str(cold_flash), "--max-cycles", "700000000",
               "--watch-read", f"{address:08x}..{address + len(source_bytes):08x}",
               "--screenshot", str(screenshot))
    if ("stop: cycle-limit" not in cold or "resets: 0" not in cold or
            hashlib.sha256(screenshot.read_bytes()).hexdigest() != HOME_SHA256):
        raise RuntimeError("archived source was read or stock Home was not reached")
    if cold_flash.read_bytes().count(source_bytes) != 1:
        raise RuntimeError("Archive source did not survive cold boot")

    metadata_flash = output / "metadata-watch.flash"
    shutil.copyfile(flash, metadata_flash)
    metadata = run(output / "metadata-watch.txt", str(cli), "run", str(bundle),
                   "--flash-file", str(metadata_flash), "--max-cycles", "700000000",
                   "--watch-read", f"{max(0x680000, address - 0x200):08x}..01000000")
    if "stop: watchpoint pc=0x00103afc" not in metadata:
        raise RuntimeError(f"Archive metadata parser watchpoint changed: {metadata[-400:]}")
    summary = {"archive_source_address": f"0x{address:08x}",
               "source_bytes": len(source_bytes),
               "source_retained_after_cold_boot": True,
               "source_read_during_cold_boot": False,
               "stock_home_reached": True,
               "archive_metadata_parser_pc": "0x00103afc",
               "evidence_dir": str(output),
               "scope": "one archived Python object, emulated guest USB, 700M boot cycles; no hardware test"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
