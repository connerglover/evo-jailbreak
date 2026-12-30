"""Exercise the v6 GCFIXD commit boundary on disposable guest flash.

The input is an exact guest-installed v6 fixture. No calculator or serial port
is accessed. The old GCFIXB hook remains active in every interrupted case.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from audit_launcher_registry import ROOT
from validate_archive_wrap import KEYS, run


FINAL_SHA256 = "a99b5bfb0c9bc8fe219666deac7c0805aceb5dbc34892ca184aa28a6ccb52f98"
SUCCESS_SCREEN_SHA256 = "e8cb17a55e3ffdab703ddb05c9d328d5028ba6c37d3a4ee2c83c822fbf1e60e1"
REFUSAL_SCREEN_SHA256 = "8d2ac9cc59faf3238a792986db45e58b52396bc776a7c329011b22d825d98b8a"
ARCHIVE = slice(16 + 0x680000, 16 + 0x1000000)
SIGNED = slice(16 + 0x380000, 16 + 0x680000)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def verified_command(output: Path, name: str, *command: str) -> dict:
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                            timeout=240)
    (output / f"{name}.txt").write_text(result.stdout + result.stderr,
                                         encoding="utf-8")
    if result.returncode:
        raise RuntimeError(f"{name} failed: {(result.stdout + result.stderr)[-700:]}")
    return json.loads(result.stdout)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed-flash", type=Path,
                        default=ROOT / ".build/guest-resident-upgrade-jj4_3oou/working.flash")
    parser.add_argument("--stage-dir", type=Path,
                        default=ROOT / ".build/resident-v6-eager-candidate-resumable/candidate")
    parser.add_argument("--source-flash", type=Path,
                        default=ROOT / ".build/resident-gc-final-gc-8sz93dfm/working.flash")
    args = parser.parse_args()
    stage_dir = args.stage_dir.resolve()
    installed = args.installed_flash.read_bytes()
    manifest = json.loads((stage_dir / "manifest.json").read_text(encoding="utf-8"))
    magic_stage = next(stage for stage in manifest["stages"] if stage["index"] == 49)
    program = Path(magic_stage["program"]).resolve()
    if (digest(installed) != FINAL_SHA256 or
            digest(program.read_bytes()) != magic_stage["program_sha256"] or
            digest(args.source_flash.read_bytes()) != manifest["source_flash_sha256"] or
            manifest["target_name"] != "GCFIXD" or
            manifest["commit_order"] != "activate new; retire old"):
        raise RuntimeError("v6 fixture, source, or resumable stage differs")
    magic_at = 16 + manifest["target_header_vma"]
    old_status_at = 16 + int(manifest["stages"][-1]["target_vma"], 16)
    header = (stage_dir / "GCFIXD.header.bin").read_bytes()
    if (installed[magic_at:magic_at + 4] != header[:4] or
            installed[old_status_at] != 0):
        raise RuntimeError("installed fixture lacks the final commit state")
    expected_two_active = bytearray(installed)
    expected_two_active[old_status_at] = 255
    output = Path(tempfile.mkdtemp(prefix="resident-v6-commit-window-",
                                   dir=ROOT / ".build"))
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    results = {}
    for count in range(5):
        case = output / f"prefix-{count}"
        case.mkdir()
        flash = case / "working.flash"
        starting = bytearray(expected_two_active)
        starting[magic_at:magic_at + 4] = header[:count] + bytes([255]) * (4 - count)
        flash.write_bytes(starting)
        reset = verified_command(case, "reset", sys.executable,
                                 str(ROOT / "tools/validate_gc_sdk_reset.py"),
                                 str(flash))
        if not reset["os_reset_ram"] or not reset["archive_and_signed_images_unchanged"]:
            raise RuntimeError(f"prefix {count} failed OS Reset RAM")
        reset_flash = Path(reset["evidence_dir"]) / "working.flash"
        if reset_flash.read_bytes()[SIGNED] != installed[SIGNED]:
            raise RuntimeError(f"prefix {count} changed signed images")
        before = reset_flash.read_bytes()
        sent = case / "sent.state"
        run(case / "send.txt", str(sender), str(bundle), str(reset_flash),
            str(program), "INSTALL", str(sent))
        if reset_flash.read_bytes()[ARCHIVE] != before[ARCHIVE]:
            raise RuntimeError(f"prefix {count} transfer changed Archive")
        screenshot = case / "magic.png"
        report = run(case / "magic.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(reset_flash), "--load-state", str(sent),
                     "--keys", KEYS, "--max-cycles", "650000000",
                     "--screenshot", str(screenshot))
        after = reset_flash.read_bytes()
        if ("resets: 0 " not in report or
                digest(screenshot.read_bytes()) != SUCCESS_SCREEN_SHA256 or
                after[ARCHIVE] != expected_two_active[ARCHIVE] or
                after[SIGNED] != installed[SIGNED]):
            raise RuntimeError(f"prefix {count} could not resume magic")
        results[f"prefix_{count}"] = {
            "os_reset_ram": True,
            "app_open_checks": True,
            "magic_resumed": count < 4,
            "idempotent_replay": count == 4,
            "evidence_dir": str(case),
            "reset_evidence_dir": reset["evidence_dir"],
        }
        print(f"prefix {count}: Reset RAM and magic boundary passed", flush=True)
    invalid = output / "invalid-prefix"
    invalid.mkdir()
    invalid_flash = invalid / "working.flash"
    damaged = bytearray(expected_two_active)
    damaged[magic_at:magic_at + 4] = bytes((0x33, 255, 255, 255))
    invalid_flash.write_bytes(damaged)
    invalid_sent = invalid / "sent.state"
    run(invalid / "send.txt", str(sender), str(bundle), str(invalid_flash),
        str(program), "INSTALL", str(invalid_sent))
    if invalid_flash.read_bytes()[ARCHIVE] != damaged[ARCHIVE]:
        raise RuntimeError("invalid-prefix transfer changed Archive")
    invalid_screen = invalid / "magic.png"
    refusal = run(invalid / "magic.txt", str(cli), "run", str(bundle),
                  "--flash-file", str(invalid_flash), "--load-state", str(invalid_sent),
                  "--keys", KEYS, "--max-cycles", "650000000",
                  "--screenshot", str(invalid_screen))
    if ("resets: 0 " not in refusal or
            digest(invalid_screen.read_bytes()) != REFUSAL_SCREEN_SHA256 or
            invalid_flash.read_bytes()[ARCHIVE] != damaged[ARCHIVE]):
        raise RuntimeError("invalid magic prefix was not refused safely")
    result = verified_command(
        output, "retirement", sys.executable,
        str(ROOT / "tools/validate_guest_resident_upgrade.py"),
        "--source-flash", str(args.source_flash.resolve()),
        "--stage-dir", str(stage_dir),
        "--resume-from", str(Path(results["prefix_2"]["reset_evidence_dir"]) / "working.flash"),
        "--start-at-index", "50")
    if not (result["guest_installed_record_matches_package"] and
            result["home_ok"] and result["apps_list_ok"]):
        raise RuntimeError("retirement from interrupted magic failed")
    summary = {"prefix_cases": results, "retirement": result,
               "stage49_program_sha256": magic_stage["program_sha256"],
               "two_active_reset": True,
               "partial_magic_resume": True,
               "invalid_magic_prefix_refused": True,
               "scope": "disposable emulator only; hardware remains disabled",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
