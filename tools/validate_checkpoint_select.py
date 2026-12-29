"""Compare read-only guest checkpoint selection with host recovery cases."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries, select
from audit_launcher_registry import ROOT, audit
from build_checkpoint_append_probe import FIXTURE_MANIFEST
from build_checkpoint_select_probe import build
from install_checkpoint import record
from validate_archive_chain import SOURCES, host_chain
from validate_archive_wrap import KEYS, run


COMPLETE_SOURCE = ROOT / ".build/checkpoint-sequence-p2wtevoc/working.flash"
EXPECTED_SCREENS = {
    "complete": "97ce0dabbf6c0d1e752004db97ff051c9859300d9f1bb1cd923ad4eeb2d649a7",
    "retired": "bca33bf90f9485ebaa59cb82098bf6c6a8294612185b37e3f2b769debad22a30",
    "corrupt": "a67efe86369b895a43685649bd44e858f729842985ef366164ea16b0966e3730",
    "bad_crc": "e8153a30cbd8821c31c3f44d0379b39f27691446e2890bdc8df0e44b67974227",
    "duplicate": "e01ebf4db305f99a2dc156c775fa185fb9f904427edcfc30140cdb9c4b306159",
    "wrong_manifest": "a67efe86369b895a43685649bd44e858f729842985ef366164ea16b0966e3730",
    "none": "dceacc970c288db76f497b80806acc88f9413f201c11996cd33e81c7e8c57484",
}
EXPECTED_RESULTS = {
    "complete": "CHECKSCAN 42 9 25", "retired": "CHECKSCAN 42 8 24",
    "corrupt": "CHECKSCAN 48", "bad_crc": "CHECKSCAN 49",
    "duplicate": "CHECKSCAN 45", "wrong_manifest": "CHECKSCAN 48",
    "none": "CHECKSCAN 43",
}


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    target = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="checkpoint-select-", dir=ROOT / ".build"))
    program = output / "CKSCAN.py"
    wrong_program = output / "CKWRONG.py"
    build(program)
    build(wrong_program, b"\x00" * 32)
    cases = {}
    for label in ("complete", "retired", "corrupt", "bad_crc", "duplicate",
                  "wrong_manifest", "none"):
        flash = output / f"{label}.flash"
        source = SOURCES[0][1] if label == "none" else COMPLETE_SOURCE
        shutil.copyfile(source, flash)
        image = bytearray(flash.read_bytes())
        if label in ("retired", "corrupt", "bad_crc"):
            entry = {item.name: item for item in entries(image)}["EA"]
            if label == "retired":
                image[16 + entry.header + 4] = 0
            else:
                source_at = 16 + entry.data + 25 + 2
                at = (source_at + 81 if label == "bad_crc" else
                      source_at + len("#EVCKP1 "))
                image[at] = ord("0") if image[at] != ord("0") else ord("1")
        elif label == "duplicate":
            free = host_chain(image)[2]
            data, header = record("EVCKPC", FIXTURE_MANIFEST, 10, 25)
            if (image[16 + free - len(data):16 + free + 44] !=
                    b"\xff" * (len(data) + 44)):
                raise RuntimeError("duplicate control target occupied")
            image[16 + free - len(data):16 + free] = data
            image[16 + free:16 + free + 44] = header
        flash.write_bytes(image)
        before = flash.read_bytes()
        expected = None
        if label not in ("corrupt", "bad_crc", "duplicate", "wrong_manifest"):
            chosen = select(before, FIXTURE_MANIFEST)
            expected = (None if chosen is None else
                        {"stage": chosen.next_stage, "sequence": chosen.sequence})
        selected_program = wrong_program if label == "wrong_manifest" else program
        sent = output / f"{label}.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
            str(selected_program), "CKSCAN", str(sent))
        screen = output / f"{label}.png"
        report = run(output / f"{label}-run.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(sent),
                     "--keys", KEYS, "--max-cycles", "650000000",
                     "--screenshot", str(screen))
        if ("resets: 0 " not in report or
                flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
                before[16 + 0x380000:16 + 0x1000000]):
            raise RuntimeError(f"{label}: guest reset or modified flash")
        digest = hashlib.sha256(screen.read_bytes()).hexdigest()
        if digest != EXPECTED_SCREENS[label]:
            raise RuntimeError(f"{label}: guest result differs from {EXPECTED_RESULTS[label]}")
        cases[label] = {"host_expected": expected,
                        "guest_result": EXPECTED_RESULTS[label],
                        "screenshot": str(screen), "screen_sha256": digest,
                        "guest_resets": 0, "flash_unchanged": True}
    result = {"cases": cases, "scope": "read-only disposable emulator control",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
