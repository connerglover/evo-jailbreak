"""Validate the read-only icon-header recovery probe on synthetic flash."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_icon_header_status import HEADER_VMA, build, expected_header
from build_icon_status import expected_holder
from validate_archive_wrap import KEYS, run


def masks(data: bytes, expected: bytes) -> tuple[int, int, int]:
    matching = blank = other = 0
    for i in range(11):
        actual = data[4 * i:4 * i + 4]
        want = expected[4 * i:4 * i + 4]
        if actual == want:
            matching |= 1 << i
        if actual == b"\xff" * 4:
            blank |= 1 << i
        if actual != want and actual != b"\xff" * 4:
            other |= 1 << i
    return matching, blank, other


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    target = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="icon-header-status-", dir=ROOT / ".build"))
    program = output / "ICONHEAD.py"
    digest = build(program)
    if program.read_bytes() != (ROOT / "deliver/ICONHEAD.py").read_bytes():
        raise RuntimeError("delivered icon header probe differs from rebuild")
    expected = expected_header()
    source = ROOT / ".build/stacked-original-app-g8bzh95o/working.flash"
    results = []
    for label, prefix in (("erased", 0), ("complete", 44)):
        flash = output / f"{label}.flash"
        shutil.copyfile(source, flash)
        contents = bytearray(flash.read_bytes())
        offset = 16 + HEADER_VMA
        if contents[offset:offset + 44] != b"\xff" * 44:
            raise RuntimeError("source header target is not erased")
        contents[offset:offset + prefix] = expected[:prefix]
        if prefix:
            holder = expected_holder()
            contents[16 + HEADER_VMA - len(holder):offset] = holder
        flash.write_bytes(contents)
        sent = output / f"{label}.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
            str(program), "ICONHEAD", str(sent))
        before = flash.read_bytes()
        screen = output / f"{label}.png"
        report = run(output / f"{label}-run.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(sent),
                     "--keys", KEYS, "--max-cycles", "650000000",
                     "--screenshot", str(screen))
        if ("resets: 0 " not in report or
                flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
                before[16 + 0x380000:16 + 0x1000000]):
            raise RuntimeError(f"{label}: header probe reset or changed flash")
        results.append({"case": label,
                        "masks": [hex(n) for n in masks(before[offset:offset + 44], expected)],
                        "screenshot_sha256": hashlib.sha256(screen.read_bytes()).hexdigest()})
    if len({r["screenshot_sha256"] for r in results}) != 2:
        raise RuntimeError("header state screens did not distinguish cases")
    summary = {"delivered_program_sha256": digest, "cases": results,
               "archive_and_signed_images_unchanged": True,
               "scope": "synthetic emulator flash; no hardware read",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
