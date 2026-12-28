"""Exercise the read-only icon status probe on disposable emulator flash."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_icon_status import build, expected_holder
from build_stage0_status import fnv
from validate_archive_wrap import KEYS, run


TARGET = 0x00FC14E8


def masks(data: bytes) -> tuple[int, int, int]:
    expected = expected_holder()
    erased = fnv(b"\xff" * 256)
    matching = blank = other = 0
    for index in range(16):
        actual = fnv(data[index * 256:(index + 1) * 256])
        want = fnv(expected[index * 256:(index + 1) * 256])
        if actual == want:
            matching |= 1 << index
        if actual == erased:
            blank |= 1 << index
        if actual != want and actual != erased:
            other |= 1 << index
    return matching, blank, other


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    target = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="icon-status-", dir=ROOT / ".build"))
    program = output / "ICONSTAT.py"
    digest = build(program)
    if program.read_bytes() != (ROOT / "deliver/ICONSTAT.py").read_bytes():
        raise RuntimeError("delivered icon status probe differs from rebuild")
    source = ROOT / ".build/stacked-original-app-g8bzh95o/working.flash"
    expected = expected_holder()
    results = []
    for label, prefix in (("erased", 0), ("stage0", 1024),
                          ("partial_stage1", 1280), ("stage1", 2048)):
        flash = output / f"{label}.flash"
        shutil.copyfile(source, flash)
        contents = bytearray(flash.read_bytes())
        if contents[16 + TARGET:16 + TARGET + 4096] != b"\xff" * 4096:
            raise RuntimeError("source icon target is not erased")
        contents[16 + TARGET:16 + TARGET + prefix] = expected[:prefix]
        flash.write_bytes(contents)
        sent = output / f"{label}.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
            str(program), "ICONSTAT", str(sent))
        before = flash.read_bytes()
        screenshot = output / f"{label}.png"
        report = run(output / f"{label}-run.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(sent),
                     "--keys", KEYS, "--max-cycles", "650000000",
                     "--screenshot", str(screenshot))
        if ("resets: 0 " not in report or
                flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
                before[16 + 0x380000:16 + 0x1000000]):
            raise RuntimeError(f"{label}: probe reset or changed flash")
        region = before[16 + TARGET:16 + TARGET + 4096]
        results.append({"case": label, "masks": [hex(n) for n in masks(region)],
                        "screenshot_sha256": hashlib.sha256(screenshot.read_bytes()).hexdigest()})
    if len({entry["screenshot_sha256"] for entry in results}) != 4:
        raise RuntimeError("status screens did not distinguish all four cases")
    summary = {"delivered_program_sha256": digest, "cases": results,
               "archive_and_signed_images_unchanged": True,
               "scope": "synthetic emulator flash; no hardware read",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
