"""Guest-install the emulator-only GCFIXC checkpoint hook stages."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_gc_checkpoint_upgrade import build
from probe_evop_runner import boot
from probe_launcher_capacity import read_ram
from validate_archive_wrap import KEYS as PYTHON_KEYS, run
from validate_layout_app_installer import INSTALL_SHA256, screenshot_matches


EXPECTED_TAG = 0x02002E0F


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_flash", type=Path)
    parser.add_argument("expected_final_flash", type=Path)
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="gc-checkpoint-guest-", dir=ROOT / ".build"))
    manifest = build(args.source_flash, output / "stages")
    flash = output / "working.flash"
    shutil.copyfile(args.source_flash, flash)
    written = []
    for stage in manifest["stages"]:
        program = Path(stage["program"])
        if hashlib.sha256(program.read_bytes()).hexdigest() != stage["program_sha256"]:
            raise RuntimeError(f"{program.name}: package hash changed")
        before = flash.read_bytes()
        sent = output / f"stage-{stage['index']:02d}-sent.state"
        run(output / f"stage-{stage['index']:02d}-send.txt", str(sender),
            str(bundle), str(flash), str(program), "INSTALL", str(sent))
        if (flash.read_bytes()[16 + 0x680000:16 + 0x1000000] !=
                before[16 + 0x680000:16 + 0x1000000]):
            raise RuntimeError(f"{program.name}: transfer changed Archive")
        screen = output / f"stage-{stage['index']:02d}.png"
        report = run(output / f"stage-{stage['index']:02d}.txt", str(cli),
                     "run", str(bundle), "--flash-file", str(flash),
                     "--load-state", str(sent), "--keys", PYTHON_KEYS,
                     "--max-cycles", "650000000", "--screenshot", str(screen))
        after = flash.read_bytes()
        target, size = int(stage["target_vma"], 16), stage["bytes"]
        lo, hi = 16 + target, 16 + target + size
        archive_lo, archive_hi = 16 + 0x680000, 16 + 0x1000000
        signed_lo = 16 + 0x380000
        no_change_expected = (stage["label"] == "data" and
                              stage["content_sha256"] ==
                              hashlib.sha256(b"\xff" * size).hexdigest())
        if ("resets: 0 " not in report or
                not screenshot_matches(screen, INSTALL_SHA256) or
                before[signed_lo:archive_lo] != after[signed_lo:archive_lo] or
                before[archive_lo:lo] != after[archive_lo:lo] or
                before[hi:archive_hi] != after[hi:archive_hi] or
                (before[lo:hi] == after[lo:hi] and not no_change_expected) or
                ("content_sha256" in stage and
                 hashlib.sha256(after[lo:hi]).hexdigest() !=
                 stage["content_sha256"])):
            raise RuntimeError(f"{program.name}: guest stage failed or escaped target")
        written.append({"index": stage["index"], "label": stage["label"],
                        "target": stage["target_vma"], "bytes": size})

    final = flash.read_bytes()
    expected = args.expected_final_flash.resolve().read_bytes()
    if final[16 + 0x380000:16 + 0x1000000] != \
            expected[16 + 0x380000:16 + 0x1000000]:
        raise RuntimeError("guest-installed GCFIXC differs from host-created fixture")
    cold = boot(output, "cold-home", cli, bundle, flash)
    ram = read_ram(cli, bundle, flash, cold,
                   {"checkpoint": (0x20140658, 4)})
    actual = int.from_bytes(ram["checkpoint"], "little")
    if actual != EXPECTED_TAG:
        raise RuntimeError(f"guest-installed selector returned {actual:#x}")
    summary = {
        "guest_stages": len(written),
        "guest_installed_flash_matches_host_fixture": True,
        "cold_boot_checkpoint_tag": f"0x{actual:08x}",
        "scope": "disposable emulator fixture; no physical installation",
        "installed_flash": str(flash),
        "evidence_dir": str(output),
    }
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
