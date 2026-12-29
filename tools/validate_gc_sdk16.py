"""Guest-install the guarded GCBOOT runner and exercise its program lifecycle."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_gc_boot_record import build as build_record
from build_gc_upgrade16 import HEADER, OLD_BOOTS, REQUIRED_HEADERS
from build_segmented_app_installer import fnv1a
from probe_current_icon_gc import SOURCE, records
from validate_archive_wrap import KEYS, run
from validate_gc_upgrade16 import rename_synthetic_users
from validate_layout_app_installer import INSTALL_SHA256, screenshot_matches


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-flash", type=Path,
                        help="already populated 16-record emulator flash")
    parser.add_argument("--install-only", action="store_true",
                        help="stop after guest installation and record checks")
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    target = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    audit(bundle)
    manifest = json.loads((ROOT / "deliver/GcSdk16/manifest.json").read_text())
    if not manifest.get("runner") or len(manifest["stages"]) != 6:
        raise RuntimeError("packaged runner candidate changed")
    output = Path(tempfile.mkdtemp(prefix="gc-sdk16-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(args.source_flash.resolve() if args.source_flash else SOURCE, flash)
    if args.source_flash is None:
        image = bytearray(flash.read_bytes())
        rename_synthetic_users(image)
        flash.write_bytes(image)
    original = flash.read_bytes()
    data, header, _ = build_record(output / "expected", runner=True)
    start = HEADER - len(data)
    if original[16 + start:16 + HEADER + 44] != b"\xff" * (len(data) + 44):
        raise RuntimeError("runner target is not erased")
    for address, expected in REQUIRED_HEADERS:
        if fnv1a(original[16 + address:16 + address + 44]) != expected:
            raise RuntimeError(f"existing header at {address:#x} changed")
    stages = []
    for stage in manifest["stages"]:
        index = stage["index"]
        program = ROOT / stage["program"]
        if hashlib.sha256(program.read_bytes()).hexdigest() != stage["program_sha256"]:
            raise RuntimeError(f"stage {index} script differs from the manifest")
        before = flash.read_bytes()
        sent = output / f"stage-{index:02d}-sent.state"
        run(output / f"stage-{index:02d}-send.txt", str(sender), str(bundle),
            str(flash), str(program), "INSTALL", str(sent))
        if flash.read_bytes()[16 + 0x680000:16 + 0x1000000] != before[16 + 0x680000:16 + 0x1000000]:
            raise RuntimeError(f"sending stage {index} changed Archive")
        screen = output / f"stage-{index:02d}.png"
        report = run(output / f"stage-{index:02d}.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(sent),
                     "--keys", KEYS, "--max-cycles", "650000000",
                     "--screenshot", str(screen))
        after = flash.read_bytes()
        if ("resets: 0 " not in report or not screenshot_matches(screen, INSTALL_SHA256) or
                after[16 + 0x380000:16 + 0x680000] != original[16 + 0x380000:16 + 0x680000]):
            raise RuntimeError(f"stage {index} did not complete normally")
        changes = [address for address in range(0x680000, 0x1000000)
                   if before[16 + address] != after[16 + address]]
        if index < 4:
            at = start + index * 1024
            if (after[16 + at:16 + at + 1024] != data[index * 1024:(index + 1) * 1024] or
                    any(address < at or address >= at + 1024 for address in changes)):
                raise RuntimeError(f"stage {index} changed outside its data block")
        elif index == 4:
            if (after[16 + HEADER:16 + HEADER + 44] != header or
                    any(address < HEADER or address >= HEADER + 44 for address in changes)):
                raise RuntimeError("header stage changed unexpected Archive bytes")
        elif changes != sorted(address + 4 for address in OLD_BOOTS):
            raise RuntimeError("retirement changed unexpected Archive bytes")
        stages.append({"index": index, "changed_bytes": len(changes)})
    installed = flash.read_bytes()
    archive = records(installed)
    if (archive["GCBOOT"]["status"] != 255 or archive["GCBOOT"]["length"] != 4096 or
            any(archive[name]["status"] != 0 for name in
                ("BOOTMARK", "BOOTEVCA", "BOOTICON"))):
        raise RuntimeError("guest installation left the wrong hook state")
    lifecycle = None
    if not args.install_only:
        report = run(output / "runner-validation.txt", "python",
                     str(ROOT / "tools/probe_evop_runner.py"), "--installed-flash", str(flash))
        lifecycle = json.loads(report)
        if (not lifecycle["program_launch_after_gc_in_same_session"] or
                not lifecycle["program_launch_after_gc_cold_boot"] or
                not lifecycle["program_launch_after_second_gc_in_same_session"] or
                not lifecycle["program_launch_after_second_gc_cold_boot"] or
                not lifecycle["final_evocolor_fallback"]):
            raise RuntimeError("guest-installed runner failed its lifecycle trial")
    summary = {"stages": stages,
               "installed_flash_sha256": hashlib.sha256(installed).hexdigest(),
               "signed_images_preserved": installed[16 + 0x380000:16 + 0x680000] ==
                   original[16 + 0x380000:16 + 0x680000],
               "lifecycle": lifecycle,
               "scope": ("guest-installed runner on supplied emulator flash; no hardware"
                         if args.source_flash else
                         "guest-installed runner on synthetic emulator flash; no hardware"),
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
