"""Check the read-only GCBOOT stage probe against six synthetic flash states."""

from __future__ import annotations

import hashlib
import json
import argparse
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_gc_boot_record import build as build_record
from build_gc_upgrade16 import DATA_SIZE, HEADER, OLD_BOOTS
from probe_current_icon_gc import SOURCE
from validate_archive_wrap import KEYS, run

SCREEN_HASHES = {
    "erased": "8e3f4ec333ca2c3abba5268bb487a1b31ec709ffc6b9d791ff8ff013985322af",
    "first": "35c529c89e579ef8c142edefd5446e61d4968f9599df7c3ecfa808cf82a7a3be",
    "data": "e1b79279240f6bf7f4af90b2d780a0c916e24446ac6941f3ae6ed3f5a2ea225d",
    "header": "72233fb6f22fc1456101074a40967444fc77c0e79cc5ec7287f7e92d603bef67",
    "retired": "63b9181536ae7c4098320f4a00223655ad99f8451528c57ed2aef780b4310990",
    "partial": "ea8ed3c55ff4de55df8c90f04448aff72dab3a073fa75b42ce7d398abb6d9706",
}
SDK_SCREEN_HASHES = {
    "erased": "8ad426390084cb03090ab40bd3ce8fd6dc8fc6e8129bd9fb39c7040faa8e882f",
    "first": "2d75442bc87cfb9c4c1ff7759825dda4e4ba2bd504c1fdd8759183d4ee6399b6",
    "data": "14fd88f0942ecf788ab68c95ada002ff925716ef32b960ee2154bd33aeaf6299",
    "header": "23d0bf2e7071af9efd1b58d93a5e86f8c6096f53a031457314f6ee796561ddab",
    "retired": "0270f986c8b5d14a3e64284a7e23689c61acbbb2ae328f8706c1496af6992dad",
    "partial": "5333cbb2eaead0a2a39d45121eb1183083d917b74c76a3992a3b16395ab3b334",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runner", action="store_true")
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    target = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="gc-sdk-stage-status16-" if args.runner else
                                   "gc-stage-status16-", dir=ROOT / ".build"))
    data, header, _ = build_record(output / "record", runner=args.runner)
    if len(data) != (4096 if args.runner else DATA_SIZE) or len(header) != 44:
        raise RuntimeError("GCBOOT record size changed")
    folder = "GcSdk16" if args.runner else "GcUpgrade16"
    manifest = json.loads((ROOT / f"deliver/{folder}/manifest.json").read_text())
    probe = ROOT / manifest["stage_status"]["program"]
    if hashlib.sha256(probe.read_bytes()).hexdigest() != manifest["stage_status"]["program_sha256"]:
        raise RuntimeError("stage-status probe differs from packaged hash")
    original = SOURCE.read_bytes()
    start = HEADER - len(data)
    if original[16 + start:16 + HEADER + 44] != b"\xff" * (len(data) + 44):
        raise RuntimeError("source target is not erased")
    blocks_total = len(data) // 1024
    cases = (
        ("erased", 0, False, False, (0,) * (blocks_total + 1), (255,) * 3),
        ("first", 1, False, False, (1,) + (0,) * blocks_total, (255,) * 3),
        ("data", blocks_total, False, False, (1,) * blocks_total + (0,), (255,) * 3),
        ("header", blocks_total, True, False, (1,) * (blocks_total + 1), (255,) * 3),
        ("retired", blocks_total, True, True, (1,) * (blocks_total + 1), (0,) * 3),
        ("partial", 0, False, False, (2,) + (0,) * blocks_total, (255,) * 3),
    )
    results = {}
    for label, blocks, has_header, retired, expected, old in cases:
        image = bytearray(original)
        for index in range(blocks):
            at = start + index * 1024
            image[16 + at:16 + at + 1024] = data[index * 1024:(index + 1) * 1024]
        if label == "partial":
            image[16 + start:16 + start + 4] = data[:4]
        if has_header:
            image[16 + HEADER:16 + HEADER + 44] = header
        if retired:
            for address in OLD_BOOTS:
                image[16 + address + 4] = 0
        flash = output / f"{label}.flash"
        flash.write_bytes(image)
        before = flash.read_bytes()
        sent = output / f"{label}-sent.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
            str(probe), "GCSTATT", str(sent))
        screen = output / f"{label}.png"
        report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(sent),
                     "--keys", KEYS, "--max-cycles", "650000000",
                     "--screenshot", str(screen))
        screenshot_hash = hashlib.sha256(screen.read_bytes()).hexdigest()
        expected_hash = (SDK_SCREEN_HASHES if args.runner else SCREEN_HASHES).get(label)
        if ("resets: 0 " not in report or
                (expected_hash is not None and screenshot_hash != expected_hash) or
                flash.read_bytes()[16 + 0x680000:16 + 0x1000000] !=
                before[16 + 0x680000:16 + 0x1000000]):
            raise RuntimeError(f"{label}: wrong output, guest reset, or Archive mutation")
        results[label] = {
            "expected": f"GCSTAGE 42 {' '.join(map(str, expected))} / OLD {' '.join(map(str, old))}",
            "screenshot_sha256": screenshot_hash,
            "archive_unchanged": True,
        }
    summary = {"cases": results, "scope": "synthetic emulator flash only",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
