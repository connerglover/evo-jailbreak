"""Test exact-word resume and refusal for the first GCFIXD write."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT, audit
from build_resident_upgrade_status import SOURCE
from validate_archive_wrap import KEYS, run


PACKAGE = ROOT / ".build/resident-distinct-postgc-candidate-v3"
EXPECTED_SCREENS = {
    "erased": "fdacb8a70dfffcaaf191c0b77ca1e230d3717c247bdffd233de92214e367c02d",
    "exact-word-prefix": "fdacb8a70dfffcaaf191c0b77ca1e230d3717c247bdffd233de92214e367c02d",
    "corrupt-first-word": "86a303b848a7bf342afea59fb106a628dcb58be420c6c49355a0f5ad526eb589",
    "occupied-later-block": "04819c3b62a5dd41f1d25b37479e6b93004a318bb5c43685a3deebd85e227001",
}


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="resident-stage0-resume-", dir=ROOT / ".build"))
    manifest = json.loads((PACKAGE / "manifest.json").read_text(encoding="utf-8"))
    stage = next(s for s in manifest["stages"] if s["index"] == 0)
    program = ROOT / stage["program"]
    if hashlib.sha256(program.read_bytes()).hexdigest() != stage["program_sha256"]:
        raise RuntimeError("stage zero program hash differs")
    original = SOURCE.read_bytes()
    data = (PACKAGE / "GCFIXD.data.bin").read_bytes()
    start = manifest["target_data_vma"]
    cases = {"erased": (original, True)}
    partial = bytearray(original)
    partial[16 + start:16 + start + 4] = data[:4]
    cases["exact-word-prefix"] = (bytes(partial), True)
    corrupt = bytearray(original)
    corrupt[16 + start:16 + start + 4] = bytes(4)
    cases["corrupt-first-word"] = (bytes(corrupt), False)
    later = bytearray(original)
    later[16 + start + 256] = 0
    cases["occupied-later-block"] = (bytes(later), False)
    results = {}
    for label, (before, should_write) in cases.items():
        flash = output / f"{label}.flash"
        flash.write_bytes(before)
        sent = output / f"{label}.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle),
            str(flash), str(program), "GD00", str(sent))
        if flash.read_bytes()[16 + 0x380000:16 + 0x1000000] != \
                before[16 + 0x380000:16 + 0x1000000]:
            raise RuntimeError(f"{label}: transfer changed flash")
        screen = output / f"{label}.png"
        report = run(output / f"{label}-run.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(sent),
                     "--keys", KEYS, "--max-cycles", "650000000",
                     "--screenshot", str(screen))
        after = flash.read_bytes()
        lo, hi = 16 + start, 16 + start + 256
        screen_hash = hashlib.sha256(screen.read_bytes()).hexdigest()
        if ("resets: 0 " not in report or
                screen_hash != EXPECTED_SCREENS[label] or
                before[16 + 0x380000:lo] != after[16 + 0x380000:lo] or
                before[hi:16 + 0x1000000] != after[hi:16 + 0x1000000] or
                (should_write and after[lo:hi] != data[:256]) or
                (not should_write and after[lo:hi] != before[lo:hi])):
            raise RuntimeError(f"{label}: unsafe stage-zero result")
        results[label] = {"wrote_expected_block": should_write,
                          "guest_resets": 0,
                          "screen_sha256": screen_hash}
    summary = {"output": str(output), "cases": results,
               "scope": "disposable emulator; no hardware writes"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
