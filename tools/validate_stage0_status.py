"""Exercise the read-only EVCOL0 recovery probe on three emulator flash states."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_stage0_status import build, expected_holder, fnv
from validate_archive_wrap import KEYS, run


TARGET = 0x00FC2740


def masks(data: bytes) -> tuple[int, int, int]:
    holder = expected_holder()
    erased = fnv(bytes([255]) * 256)
    matching = blank = other = 0
    for index in range(16):
        actual = fnv(data[index * 256:(index + 1) * 256])
        if actual == fnv(holder[index * 256:(index + 1) * 256]):
            matching |= 1 << index
        if actual == erased:
            blank |= 1 << index
        if actual != fnv(holder[index * 256:(index + 1) * 256]) and actual != erased:
            other |= 1 << index
    return matching, blank, other


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="stage0-status-", dir=ROOT / ".build"))
    program = output / "EVCSTAT.py"
    build(program)
    if program.read_bytes() != (ROOT / "deliver/EVCSTAT.py").read_bytes():
        raise RuntimeError("delivered recovery probe differs from rebuild")
    blank_flash = ROOT / ".build/smartpad-reinstall-9lnbizzd/working.flash"
    full_flash = ROOT / ".build/stacked-original-app-tndt71rl/intermediate.flash"
    results = []
    for label, seed, prefix in (("erased", blank_flash, 0),
                                ("complete", full_flash, 4096),
                                ("partial", blank_flash, 1024)):
        flash = output / f"{label}.flash"
        shutil.copyfile(seed, flash)
        if label == "partial":
            contents = bytearray(flash.read_bytes())
            contents[16 + TARGET:16 + TARGET + prefix] = expected_holder()[:prefix]
            flash.write_bytes(contents)
        before = flash.read_bytes()
        region = before[16 + TARGET:16 + TARGET + 4096]
        if label == "erased" and region != bytes([255]) * 4096:
            raise RuntimeError("control target is not erased")
        if label == "complete" and region != expected_holder():
            raise RuntimeError("complete holder fixture differs")
        sent = output / f"{label}-sent.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
            str(program), "EVCSTAT", str(sent))
        if flash.read_bytes()[16 + 0x380000:16 + 0x1000000] != before[16 + 0x380000:16 + 0x1000000]:
            raise RuntimeError(f"{label}: probe transfer changed Archive or signed images")
        screen = output / f"{label}.png"
        report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(sent),
                     "--keys", KEYS, "--max-cycles", "650000000",
                     "--screenshot", str(screen))
        if ("resets: 0 " not in report or
                flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
                before[16 + 0x380000:16 + 0x1000000]):
            raise RuntimeError(f"{label}: probe reset or changed flash")
        results.append({"case": label, "expected_masks": [hex(n) for n in masks(region)],
                        "screen_sha256": hashlib.sha256(screen.read_bytes()).hexdigest()})
    if len({r["screen_sha256"] for r in results}) != 3:
        raise RuntimeError("three recovery states did not show distinct screens")
    result = {"delivered_program_sha256": hashlib.sha256(program.read_bytes()).hexdigest(),
              "cases": results, "archive_and_signed_images_unchanged": True,
              "scope": "synthetic erased, complete, and partial Archive states; no hardware",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
