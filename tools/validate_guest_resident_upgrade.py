"""Guest-install the guarded 12 KiB resident GCFIXB emulator candidate."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile
import argparse

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_resident_upgrade import SOURCE, DONOR, build
from probe_apps_menu_regression import FIXED_APPS_LIST_SHA256, KEYS as APPS_KEYS
from validate_archive_wrap import HOME_SHA256, KEYS as PYTHON_KEYS, run


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-flash", type=Path, default=SOURCE)
    parser.add_argument("--stage-dir", type=Path)
    parser.add_argument("--stop-after", type=int)
    parser.add_argument("--resume-from", type=Path)
    parser.add_argument("--start-at-index", type=int, default=0)
    args = parser.parse_args()
    if bool(args.resume_from) != (args.start_at_index > 0):
        parser.error("--resume-from and positive --start-at-index are required together")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="guest-resident-upgrade-",
                                   dir=ROOT / ".build"))
    stage_dir = args.stage_dir or output / "stages"
    manifest = (json.loads((stage_dir / "manifest.json").read_text(encoding="utf-8"))
                if args.stage_dir else build(args.source_flash, DONOR, stage_dir))
    flash = output / "working.flash"
    original = args.source_flash.read_bytes()
    if hashlib.sha256(original).hexdigest() != manifest["source_flash_sha256"]:
        raise RuntimeError("source flash differs from stage package")
    starting = args.resume_from.read_bytes() if args.resume_from else original
    if starting[16 + 0x380000:16 + 0x680000] != \
            original[16 + 0x380000:16 + 0x680000]:
        raise RuntimeError("resume source signed images differ")
    target_name = manifest.get("target_name", "GCFIXB")
    if args.resume_from:
        prior = [e for e in entries(starting)
                 if e.name == "GCFIXB" and e.status == 255]
        next_stage = next((stage for stage in manifest["stages"]
                           if stage["index"] >= args.start_at_index), None)
        target = manifest["target_data_vma"]
        if len(prior) != 1 or prior[0].length != 4096 or next_stage is None:
            raise RuntimeError("resume source lacks the old active hook")
        if next_stage["label"] == "data":
            prefix = int(next_stage["target_vma"], 16) - target
            if starting[16 + target:16 + target + prefix] != \
                    (stage_dir / f"{target_name}.data.bin").read_bytes()[:prefix]:
                raise RuntimeError("resume prefix differs from packaged record")
        elif target_name == "GCFIXD" and next_stage["label"] == "retire-old-GCFIXB":
            active = [e for e in entries(starting)
                      if e.name == "GCFIXD" and e.status == 255]
            if len(active) != 1 or active[0].length != 12288:
                raise RuntimeError("resume source lacks active GCFIXD")
        else:
            raise RuntimeError("unsupported resume boundary")
    flash.write_bytes(starting)
    written = []
    for stage in manifest["stages"]:
        index = stage["index"]
        if index < args.start_at_index:
            continue
        program = Path(stage["program"])
        if digest(program) != stage["program_sha256"]:
            raise RuntimeError(f"stage {index} program hash changed")
        before = flash.read_bytes()
        sent = output / f"stage-{index:02d}-sent.state"
        run(output / f"stage-{index:02d}-send.txt", str(sender), str(bundle),
            str(flash), str(program), "INSTALL", str(sent))
        if flash.read_bytes()[16 + 0x680000:16 + 0x1000000] != \
                before[16 + 0x680000:16 + 0x1000000]:
            raise RuntimeError(f"stage {index} transfer changed Archive")
        screen = output / f"stage-{index:02d}.png"
        report = run(output / f"stage-{index:02d}.txt", str(cli), "run",
                     str(bundle), "--flash-file", str(flash),
                     "--load-state", str(sent), "--keys", PYTHON_KEYS,
                     "--max-cycles", "650000000", "--screenshot", str(screen))
        after = flash.read_bytes()
        target, size = int(stage["target_vma"], 16), stage["bytes"]
        lo, hi = 16 + target, 16 + target + size
        if ("resets: 0 " not in report or
                before[16 + 0x380000:16 + 0x680000] !=
                after[16 + 0x380000:16 + 0x680000] or
                before[16 + 0x680000:lo] != after[16 + 0x680000:lo] or
                before[hi:16 + 0x1000000] != after[hi:16 + 0x1000000] or
                before[lo:hi] == after[lo:hi] or
                ("content_sha256" in stage and
                 hashlib.sha256(after[lo:hi]).hexdigest() !=
                 stage["content_sha256"])):
            raise RuntimeError(f"stage {index} failed or escaped target")
        written.append(index)
        if index == args.stop_after:
            partial = flash.read_bytes()
            old = [e for e in entries(partial)
                   if e.name == "GCFIXB" and e.status == 255]
            if len(old) != 1 or old[0].length != 4096:
                raise RuntimeError("interrupted data stage retired the old hook")
            result = {"output": str(output), "guest_stages": len(written),
                      "stopped_after": index, "old_hook_active": True,
                      "scope": "disposable emulator partial install"}
            (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                                  encoding="utf-8")
            print(json.dumps(result, indent=2))
            return
    final = flash.read_bytes()
    old = [e for e in entries(final) if e.name == "GCFIXB"]
    replacement = [e for e in entries(final) if e.name == target_name
                   and e.length == 12288]
    free = manifest["target_header_vma"]
    start = manifest["target_data_vma"]
    if (len(old) != (2 if target_name == "GCFIXB" else 1) or
            len(replacement) != 1 or replacement[0].status != 255 or
            [e.status for e in old if e.length == 4096] != [0] or
            final[16 + start:16 + free] !=
            (stage_dir / f"{target_name}.data.bin").read_bytes() or
            final[16 + free:16 + free + 44] !=
            (stage_dir / f"{target_name}.header.bin").read_bytes()):
        raise RuntimeError(f"guest-installed {target_name} differs from packaged record")
    installed = final[16 + 0x380000:16 + 0x1000000]
    home_state = output / "home.state"
    home_screen = output / "home.png"
    home_report = run(output / "home.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--keys", "wait=300",
                      "--max-cycles", "700000000", "--save-state", str(home_state),
                      "--screenshot", str(home_screen))
    if ("resets: 0 " not in home_report or
            digest(home_screen) != HOME_SHA256 or
            flash.read_bytes()[16 + 0x380000:16 + 0x1000000] != installed):
        raise RuntimeError("installed resident record failed cold Home")
    apps_screen = output / "apps.png"
    apps_report = run(output / "apps.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state", str(home_state),
                      "--keys", APPS_KEYS, "--max-cycles", "2200000000",
                      "--screenshot", str(apps_screen))
    if ("resets: 0 " not in apps_report or
            digest(apps_screen) != FIXED_APPS_LIST_SHA256 or
            flash.read_bytes()[16 + 0x380000:16 + 0x1000000] != installed):
        raise RuntimeError("installed resident record failed Apps list")
    result = {"output": str(output), "guest_stages": len(written),
              "resumed_after_reset": bool(args.resume_from),
              "guest_installed_record_matches_package": True,
              "home_ok": True, "apps_list_ok": True,
              "signed_images_unchanged":
                  final[16 + 0x380000:16 + 0x680000] ==
                  original[16 + 0x380000:16 + 0x680000],
              "scope": "disposable emulator only; no hardware installation"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
