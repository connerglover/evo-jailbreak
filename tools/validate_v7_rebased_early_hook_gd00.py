"""Guest-test a noncolliding GD00 target below an installed resident hook.

This is one manually invoked stage on disposable emulator flash. It does not
provide a boot-time stage callback or touch the physical calculator.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_segmented_app_installer import fnv1a, make_stage
from validate_archive_wrap import KEYS, run


SOURCE = ROOT / ".build/guest-resident-upgrade-ta8aqbsi/working.flash"
SOURCE_SHA = "8bc4109ff5b322d95d054e8df633c0671095731fdb4fcfb1bf91c9883f134010"
DATA = ROOT / ".build/resident-v7-source-a/candidate/GCFIXD.data.bin"
DATA_SHA = "752b7af2d02d7df4ba60b04070634c92f6da36ec543b14cc8cff65e143e8e3ec"
SIGNED = slice(16 + 0x380000, 16 + 0x680000)
PERSISTENT = slice(16 + 0x380000, 16 + 0x1000000)
EXPECTED_SCREEN = {
    "erased": "fdacb8a70dfffcaaf191c0b77ca1e230d3717c247bdffd233de92214e367c02d",
    "occupied": "04819c3b62a5dd41f1d25b37479e6b93004a318bb5c43685a3deebd85e227001",
}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def active_records(image: bytes) -> list[tuple[str, int, str]]:
    return sorted((item.name, item.header,
                   digest(image[16 + item.data:16 + item.header + 44]))
                  for item in entries(image) if item.status == 255)


def main() -> None:
    source = SOURCE.read_bytes()
    data = DATA.read_bytes()
    if digest(source) != SOURCE_SHA or digest(data) != DATA_SHA or len(data) != 12288:
        raise RuntimeError("pinned source or GCFIXD data differs")
    chain = entries(source)
    installed = [item for item in chain if item.name == "GCFIXD" and item.status == 255]
    if len(chain) != 15 or len(installed) != 1 or installed[0].length != 12288:
        raise RuntimeError("guest source lacks the unique active 12 KiB hook")
    hook = installed[0]
    free = hook.data - 44
    start = free - 12288
    span = source[16 + start:16 + free + 44]
    if (free != 0x00FBD8BC or start != 0x00FBA8BC or
            span != b"\xff" * 12332):
        raise RuntimeError("rebased target is not the complete erased 12 KiB record span")
    keys = tuple((item.header, fnv1a(source[16 + item.header:16 + item.header + 44]))
                 for item in chain if item.name in ("APPIMG", "EVCAPP", "ICOAPP")
                 and item.status == 255)
    if len(keys) != 3:
        raise RuntimeError("three prior App headers are required")
    hook_record = source[16 + hook.data:16 + hook.header + 44]
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="v7-rebased-gd00-", dir=ROOT / ".build"))
    stage = make_stage(output, 0, "rebased-data", start, data[:256],
                       preflight=(start, 12332, fnv1a(span)),
                       required_headers=keys,
                       required_spans=((hook.data, len(hook_record), fnv1a(hook_record)),))
    program = Path(stage["program"])
    cases = {}
    for label in ("erased", "occupied"):
        flash = output / f"{label}.flash"
        shutil.copyfile(SOURCE, flash)
        if label == "occupied":
            image = bytearray(flash.read_bytes())
            image[16 + start] = 0
            flash.write_bytes(image)
        before = flash.read_bytes()
        prior_active = active_records(before)
        state = output / f"{label}-sent.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
            str(program), "GD00", str(state))
        if flash.read_bytes()[PERSISTENT] != before[PERSISTENT]:
            raise RuntimeError(f"{label}: RAM stage transfer changed persistent flash")
        screen = output / f"{label}.png"
        report = run(output / f"{label}-run.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(state),
                     "--keys", KEYS, "--max-cycles", "650000000",
                     "--screenshot", str(screen))
        after = flash.read_bytes()
        changed = [i - 16 for i, (a, b) in enumerate(zip(before, after))
                   if a != b and 0x380000 <= i - 16 < 0x1000000]
        if ("resets: 0 " not in report or digest(screen.read_bytes()) != EXPECTED_SCREEN[label] or
                after[SIGNED] != before[SIGNED] or active_records(after) != prior_active or
                len(entries(after)) != 15):
            raise RuntimeError(f"{label}: screen, Archive chain, signed bytes, or reset differs")
        if label == "erased":
            if (not changed or any(not start <= address < start + 256 for address in changed) or
                    after[16 + start:16 + start + 256] != data[:256] or
                    after[16 + start + 256:16 + free + 44] != b"\xff" * (12332 - 256)):
                raise RuntimeError("rebased GD00 did not write only its exact block")
        elif changed or after[PERSISTENT] != before[PERSISTENT]:
            raise RuntimeError("occupied target changed persistent flash")
        cases[label] = {"result": "NATIVE 42" if label == "erased" else "NATIVE 46",
                        "persistent_bytes_changed": len(changed),
                        "screen_sha256": EXPECTED_SCREEN[label]}
    result = {"source_sha256": SOURCE_SHA, "source_record_count": len(chain),
              "source_free_vma": f"0x{free:08x}",
              "rebased_target_vma": f"0x{start:08x}",
              "target_span_bytes": 12332,
              "stage": stage, "cases": cases,
              "scope": "guest-transferred, manually run emulator stage; no boot auto-resume or hardware",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
