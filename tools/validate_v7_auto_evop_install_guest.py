"""Install the auto-EVOP GCFIXC through every guarded guest stage.

This uses a copied emulator flash image and the pinned, source-built guest
package. It never opens a physical USB port or changes the source fixture.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from validate_archive_wrap import KEYS as PYTHON_KEYS, run
from validate_layout_app_installer import INSTALL_SHA256, screenshot_matches
from build_v7_auto_evop_hook_guest import build as build_package


PACKAGE = ROOT / ".build/v7-auto-evop-candidate-resume-a"
STAGE_PACKAGE = ROOT / ".build/v7-auto-evop-stage-resume-2520-a"
DATA_SHA256 = "f1c9f807c6237e9077450b31486a9b462b0f1a1b3ee00c23eca8c4ac2dcc2bf8"
STAGE_DATA_SHA256 = "b1c291f61eaa1a5404fe0291f8d0e1cbb8639a94713222774431189b0b08f4c1"
HEADER_SHA256 = "5013bd067b21d3e306f3927febc49e071a500e6c1e0a15915bc6d1576f8135e8"
STAGE0_SHA256 = "81c627b875d8592d3d4ffdc754d1a6a064ce366e4cc5295c0d53ded8882d921c"
PERSISTENT = slice(16 + 0x380000, 16 + 0x1000000)
SIGNED = slice(16 + 0x380000, 16 + 0x680000)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def checked_package(package: Path, data_sha256: str, carrier_length: int) -> tuple[dict, bytes, bytes]:
    manifest = json.loads((package / "manifest.json").read_text(encoding="utf-8"))
    data = (package / "GCFIXC.data.bin").read_bytes()
    header = (package / "GCFIXC.header.bin").read_bytes()
    stages = manifest["stages"]
    if (len(data) != 7168 or len(header) != 44 or sha(data) != data_sha256 or
            sha(header) != HEADER_SHA256 or
            manifest["new_data_sha256"] != data_sha256 or
            manifest["new_header_sha256"] != HEADER_SHA256 or
            manifest["carrier_length"] != carrier_length or
            stages[0]["program_sha256"] != STAGE0_SHA256 or
            [row["index"] for row in stages] !=
            [0, 1, 2, 3, *range(6, 28), 28, 29, 30]):
        raise RuntimeError("source-built auto-EVOP package differs")
    for row in stages:
        path = Path(row["program"]).resolve()
        if (not path.is_relative_to((package / "stages").resolve()) or
                path.suffix != ".py" or sha(path.read_bytes()) != row["program_sha256"]):
            raise RuntimeError(f"guarded stage {row['index']} program differs")
    return manifest, data, header


def main() -> dict:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage-resume-2520", action="store_true")
    args = parser.parse_args()
    package = STAGE_PACKAGE if args.stage_resume_2520 else PACKAGE
    data_sha256 = STAGE_DATA_SHA256 if args.stage_resume_2520 else DATA_SHA256
    carrier_length = 2520 if args.stage_resume_2520 else 1340
    if not package.exists():
        build_package(package, carrier_length=carrier_length)
    source = SOURCE.read_bytes()
    if sha(source) != SOURCE_SHA256:
        raise RuntimeError("source flash fixture differs")
    manifest, data, header = checked_package(package, data_sha256, carrier_length)
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    emulator = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = emulator / "evo-cli.exe", emulator / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="v7-auto-evop-install-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(SOURCE, flash)
    old = [item for item in entries(source)
           if item.name == "GCFIXC" and item.status == 255]
    if len(old) != 1 or old[0].length != 6144:
        raise RuntimeError("old active hook differs")

    completed = []
    for row in manifest["stages"]:
        index = row["index"]
        before = flash.read_bytes()
        sent_state = output / f"stage-{index:02d}-sent.state"
        run(output / f"stage-{index:02d}-send.txt", str(sender), str(bundle),
            str(flash), row["program"], "INSTALL", str(sent_state))
        sent = flash.read_bytes()
        if sent[PERSISTENT] != before[PERSISTENT]:
            raise RuntimeError(f"stage {index}: RAM transfer changed persistent flash")
        screen = output / f"stage-{index:02d}.png"
        report = run(output / f"stage-{index:02d}.txt", str(cli), "run",
                     str(bundle), "--flash-file", str(flash), "--load-state",
                     str(sent_state), "--keys", PYTHON_KEYS, "--max-cycles",
                     "650000000", "--screenshot", str(screen))
        after = flash.read_bytes()
        address = int(row["target_vma"], 16)
        size = row["bytes"]
        lo, hi = 16 + address, 16 + address + size
        expected = (data[address - int(manifest["new_record_data"], 16):
                         address - int(manifest["new_record_data"], 16) + size]
                    if row["label"] == "data" else
                    header[4:] if row["label"] == "header-tail" else
                    b"\0" if row["label"] == "retire-old-GCFIXC" else
                    header[:4] if row["label"] == "header-magic" else None)
        if (expected is None or len(expected) != size or
                "resets: 0 " not in report or
                not screenshot_matches(screen, INSTALL_SHA256) or
                before[SIGNED] != after[SIGNED] or
                before[16 + 0x680000:lo] != after[16 + 0x680000:lo] or
                before[hi:16 + 0x1000000] != after[hi:16 + 0x1000000] or
                after[lo:hi] != expected or before[lo:hi] == after[lo:hi]):
            raise RuntimeError(f"stage {index}: write, screen, or byte boundary differs")
        completed.append(index)

    expected = bytearray(source)
    start = int(manifest["new_record_data"], 16)
    head = int(manifest["new_record_header"], 16)
    expected[16 + start:16 + start + len(data)] = data
    expected[16 + head:16 + head + len(header)] = header
    expected[16 + old[0].header + 4] = 0
    final = flash.read_bytes()
    hooks = [item for item in entries(final)
             if item.name == "GCFIXC" and item.status == 255]
    if (final[PERSISTENT] != expected[PERSISTENT] or len(hooks) != 1 or
            hooks[0].length != 7168 or final[SIGNED] != source[SIGNED]):
        raise RuntimeError("guest-installed hook differs from host fixture")
    result = {"scope": "29 guarded guest stages; emulator only",
              "source_sha256": SOURCE_SHA256, "hook_data_sha256": data_sha256,
              "carrier_length": carrier_length,
              "completed_stages": completed,
              "guest_installed_matches_host_fixture": True,
              "signed_unchanged": True, "output": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
