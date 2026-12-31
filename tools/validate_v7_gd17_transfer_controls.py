"""Refusal and interrupted-word controls for the portable guest-only ZIP."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from audit_launcher_registry import ROOT
from run_v7_gd17_transfer_guest import (PERSISTENT, SIGNED, digest,
                                         verify_package, verify_inputs)
from validate_v7_gd17_migration_controls import (first_word_variants,
                                                   native_trial)


def refused(label: str, args: list[str], output: Path, contains: str) -> None:
    result = subprocess.run(("python", str(ROOT / "tools/run_v7_gd17_transfer_guest.py"),
                             *args, "--output-root", str(output)), cwd=ROOT,
                            capture_output=True, text=True, timeout=90)
    if result.returncode == 0 or contains not in result.stderr:
        raise RuntimeError(f"{label} did not refuse as expected: {result.stdout} {result.stderr}")
    if output.exists():
        raise RuntimeError(f"{label} created output before refusing")


def main() -> dict:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, required=True)
    parser.add_argument("--source-flash", type=Path, required=True)
    parser.add_argument("--backup-dir", type=Path, required=True)
    args = parser.parse_args()
    package_zip, source_path = args.package.resolve(), args.source_flash.resolve()
    backups = args.backup_dir.resolve()
    manifest = verify_package(package_zip)
    source = source_path.read_bytes()
    verify_inputs(source, backups, manifest)
    folder = Path(tempfile.mkdtemp(prefix="v7-gd17-transfer-controls-", dir=ROOT / ".build"))
    common = ["--package", str(package_zip), "--source-flash", str(source_path),
              "--backup-dir", str(backups)]
    damaged_backups = folder / "damaged-backups"
    damaged_backups.mkdir()
    for path in backups.glob("baseline-*.bin"):
        shutil.copyfile(path, damaged_backups / path.name)
    copy = next(damaged_backups.glob("baseline-EzDcSave-*.bin"))
    raw = bytearray(copy.read_bytes())
    raw[0] ^= 1
    copy.write_bytes(raw)
    refused("damaged backup", [*common[:4], "--backup-dir", str(damaged_backups)],
            folder / "damaged-backup-output", "backup SHA-256 differs")
    damaged_user = bytearray(source)
    ez_vma = 0x00fc19a4
    damaged_user[16 + ez_vma] ^= 1
    damaged_user_path = folder / "damaged-user.flash"
    damaged_user_path.write_bytes(damaged_user)
    refused("damaged user", ["--package", str(package_zip), "--source-flash",
                             str(damaged_user_path), "--backup-dir", str(backups)],
            folder / "damaged-user-output", "guest input differs")
    damaged_signed = bytearray(source)
    damaged_signed[SIGNED.start + 4096] ^= 1
    damaged_signed_path = folder / "damaged-signed.flash"
    damaged_signed_path.write_bytes(damaged_signed)
    refused("damaged signed", ["--package", str(package_zip), "--source-flash",
                               str(damaged_signed_path), "--backup-dir", str(backups)],
            folder / "damaged-signed-output", "guest input differs")

    claim_root = folder / "ambiguous-claim"
    result = subprocess.run(("python", str(ROOT / "tools/run_v7_gd17_transfer_guest.py"),
                             *common, "--output-root", str(claim_root),
                             "--stop-after-claim", "0"), cwd=ROOT,
                            capture_output=True, text=True, timeout=90)
    claim = claim_root / "steps/000-d-18/claim.json"
    if result.returncode == 0 or not claim.exists() or (claim.parent / "complete.json").exists():
        raise RuntimeError("ambiguous claim control did not stop before transfer")
    initial_sha = digest((claim_root / "working.flash").read_bytes())
    result = subprocess.run(("python", str(ROOT / "tools/run_v7_gd17_transfer_guest.py"),
                             *common, "--output-root", str(claim_root), "--resume"),
                            cwd=ROOT, capture_output=True, text=True, timeout=90)
    if (result.returncode == 0 or "incomplete one-use claim" not in result.stderr or
            digest((claim_root / "working.flash").read_bytes()) != initial_sha):
        raise RuntimeError("ambiguous claim resumed or changed flash")

    with tempfile.TemporaryDirectory(prefix="v7-gd17-package-", dir=folder) as temporary:
        package = Path(temporary) / "package"
        verify_package(package_zip, package)
        stage = manifest["stages"][0]
        if stage["id"] != "d:18":
            raise RuntimeError("portable first stage is no longer GD18")
        program = package / stage["program"]
        target = 16 + int(stage["target_vma"], 16)
        wanted = (package / "d/GCFIXD.data.bin").read_bytes()[18 * 256:19 * 256]
        if source[target:target + 256] != b"\xff" * 256:
            raise RuntimeError("GD18 source target is not erased")
        compatible, incompatible = first_word_variants(wanted)
        good = bytearray(source)
        good[target:target + 256] = compatible
        completed, native42 = native_trial("compatible", bytes(good), program,
                                           folder / "compatible")
        if (completed[target:target + 256] != wanted or
                completed[PERSISTENT.start:target] != good[PERSISTENT.start:target] or
                completed[target + 256:PERSISTENT.stop] != good[target + 256:PERSISTENT.stop]):
            raise RuntimeError("portable GD18 compatible interrupted word did not finish")
        bad = bytearray(source)
        bad[target:target + 256] = incompatible
        refused_flash, refusal_screen = native_trial("incompatible", bytes(bad), program,
                                                      folder / "incompatible")
        if refused_flash[PERSISTENT] != bad[PERSISTENT] or refusal_screen == native42:
            raise RuntimeError("portable GD18 incompatible interrupted word wrote flash")
    summary = {
        "package_sha256": digest(package_zip.read_bytes()),
        "corrected_source_sha256": digest(source),
        "damaged_backup_refused_before_output": True,
        "damaged_user_refused_before_output": True,
        "damaged_signed_refused_before_output": True,
        "ambiguous_claim_refused_before_writer": True,
        "compatible_partial_word_completed": True,
        "incompatible_partial_word_zero_write": True,
        "physical_dispatch_enabled": False,
        "scope": "disposable emulator; host-seeded partial words",
        "evidence_dir": str(folder),
    }
    (folder / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    main()
