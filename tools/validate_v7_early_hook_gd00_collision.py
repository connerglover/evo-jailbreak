"""Guest-test the GD00 source-layout guard against an earlier resident hook.

This is a disposable emulator control. It does not install a boot callback or
authorize any physical writer.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from validate_archive_wrap import KEYS, run


STAGE = ROOT / ".build/resident-v7-source-a/candidate/stage-00-data.py"
SOURCE = ROOT / ".build/resident-gc-final-gc-8sz93dfm/working.flash"
EARLY_HOOK = ROOT / ".build/guest-resident-upgrade-ta8aqbsi/working.flash"
STAGE_SHA = "72d9122aea12b782f91d48b0962650aad35b2578513cc4f55c7594ef5a0faf38"
SOURCE_SHA = "1e176a068dbcacd6e1b1117587823f5301b70b671ae38123df328cdac7c6c7eb"
EARLY_HOOK_SHA = "8bc4109ff5b322d95d054e8df633c0671095731fdb4fcfb1bf91c9883f134010"
TARGET = 0x00FBD8E8
BLOCK_SHA = "9f92bc367c5637f4f65ac2051eff1ee77750d241dc0a3c555ab70d0d7a88cdec"
SCREEN_SHA = {"source": "fdacb8a70dfffcaaf191c0b77ca1e230d3717c247bdffd233de92214e367c02d",
              "early_hook": "04819c3b62a5dd41f1d25b37479e6b93004a318bb5c43685a3deebd85e227001"}
SIGNED = slice(16 + 0x380000, 16 + 0x680000)
PERSISTENT = slice(16 + 0x380000, 16 + 0x1000000)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def active(image: bytes) -> dict[str, str]:
    return {f"{item.name}@{item.header:08x}": digest(
                image[16 + item.data:16 + item.header + 44])
            for item in entries(image) if item.status == 255}


def main() -> None:
    if (digest(STAGE.read_bytes()) != STAGE_SHA or
            digest(SOURCE.read_bytes()) != SOURCE_SHA or
            digest(EARLY_HOOK.read_bytes()) != EARLY_HOOK_SHA):
        raise RuntimeError("pinned GD00 control input changed")
    manifest = json.loads((STAGE.parent / "manifest.json").read_text())
    first = manifest["stages"][0]
    if (first["index"] != 0 or int(first["target_vma"], 16) != TARGET or
            first["content_sha256"] != BLOCK_SHA or
            first["program_sha256"] != STAGE_SHA):
        raise RuntimeError("GD00 source manifest changed")
    source = SOURCE.read_bytes()
    early = EARLY_HOOK.read_bytes()
    source_hooks = [(e.name, e.status, e.length) for e in entries(source)
                    if e.name.startswith("GCFIX") and e.status == 255]
    early_hooks = [(e.name, e.status, e.length) for e in entries(early)
                   if e.name.startswith("GCFIX") and e.status == 255]
    if (source_hooks != [("GCFIXB", 255, 4096)] or
            early_hooks != [("GCFIXD", 255, 12288)] or
            source[16 + TARGET:16 + TARGET + 256] != b"\xff" * 256 or
            early[16 + TARGET:16 + TARGET + 256] == b"\xff" * 256):
        raise RuntimeError("source and resident target layouts do not differ as expected")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="v7-early-hook-gd00-collision-", dir=ROOT / ".build"))
    cases = {}
    for label, seed in (("source", SOURCE), ("early_hook", EARLY_HOOK)):
        flash = output / f"{label}.flash"
        shutil.copyfile(seed, flash)
        before = flash.read_bytes()
        sent = output / f"{label}-sent.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
            str(STAGE), "GD00", str(sent))
        if flash.read_bytes()[PERSISTENT] != before[PERSISTENT]:
            raise RuntimeError(f"{label}: RAM Python transfer touched persistent flash")
        screen = output / f"{label}.png"
        report = run(output / f"{label}-run.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(sent),
                     "--keys", KEYS, "--max-cycles", "650000000",
                     "--screenshot", str(screen))
        after = flash.read_bytes()
        changed = [i - 16 for i, (a, b) in enumerate(zip(before, after))
                   if a != b and 0x380000 <= i - 16 < 0x1000000]
        if ("resets: 0 " not in report or digest(screen.read_bytes()) != SCREEN_SHA[label] or
                after[SIGNED] != before[SIGNED] or active(after) != active(before)):
            raise RuntimeError(f"{label}: guest result, signed image, or active Archive differs")
        if label == "source":
            if (not changed or any(not TARGET <= i < TARGET + 256 for i in changed) or
                    digest(after[16 + TARGET:16 + TARGET + 256]) != BLOCK_SHA):
                raise RuntimeError("GD00 did not write its one canonical block")
        elif changed or after[PERSISTENT] != before[PERSISTENT]:
            raise RuntimeError("GD00 wrote persistent flash on the incompatible resident layout")
        cases[label] = {"screen_sha256": SCREEN_SHA[label],
                        "result": "NATIVE 42" if label == "source" else "NATIVE 46",
                        "changed_persistent_bytes": len(changed)}
    result = {"stage_sha256": STAGE_SHA, "GD00_target_vma": f"0x{TARGET:08x}",
              "cases": cases, "signed_and_active_archive_preserved": True,
              "scope": "disposable guest emulator, manual Python stage execution; no boot invocation",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
