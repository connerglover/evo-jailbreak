"""Run a portable GD17 -> D -> E package only in a disposable emulator.

Each guest writer receives a one-use claim before transfer. Resume skips
verified completed claims and refuses any claim without a completed result.
There is deliberately no serial or physical dispatch mode.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import zipfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from validate_archive_wrap import KEYS as PYTHON_KEYS, run


PHYSICAL_DISPATCH_ENABLED = False
FORMAT = "v7-gd17-dual-transfer-guest-v1"
NATIVE42_SHA = "e8cb17a55e3ffdab703ddb05c9d328d5028ba6c37d3a4ee2c83c822fbf1e60e1"
PERSISTENT = slice(16 + 0x380000, 16 + 0x1000000)
SIGNED = slice(16 + 0x380000, 16 + 0x680000)
BUNDLE = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
CLI = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
SENDER = ROOT / "target/release/evo-jailbreak.exe"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_once(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())


def safe_name(value: str) -> bool:
    path = PurePosixPath(value)
    return (value == path.as_posix() and not path.is_absolute() and
            len(path.parts) > 0 and all(part not in (".", "..") for part in path.parts))


def verify_package(zip_path: Path, package: Path | None = None) -> dict:
    with zipfile.ZipFile(zip_path) as archive:
        names = archive.namelist()
        if (len(names) != len(set(names)) or any(not safe_name(name) for name in names) or
                "manifest.json" not in names):
            raise RuntimeError("unsafe or duplicate package ZIP entries")
        manifest = json.loads(archive.read("manifest.json"))
        files = manifest.get("files", {})
        if (manifest.get("format") != FORMAT or
                manifest.get("physical_dispatch_enabled") is not False or
                set(names) != set(files) | {"manifest.json"} or
                len(manifest.get("stages", [])) != 67):
            raise RuntimeError("portable package schema or stage count changed")
        for name, expected in files.items():
            if not safe_name(name) or digest(archive.read(name)) != expected:
                raise RuntimeError(f"package file {name} changed")
        if package is not None:
            if package.exists():
                raise RuntimeError("package extraction target already exists")
            package.mkdir(parents=True)
            for name in names:
                target = package / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(archive.read(name))
    return manifest


def verify_inputs(image: bytes, backups: Path, manifest: dict) -> None:
    info = manifest["input"]
    if (digest(image) != info["guest_GD17_flash_sha256"] or
            digest(image[SIGNED]) != info["signed_region_sha256"] or
            len(entries(image)) != 14):
        raise RuntimeError("guest input differs from physical-content GD17 manifest")
    users = info["user_archive_records"]
    exports = info["physical_backup_exports"]
    if len(users) != 13 or set(users) != set(exports):
        raise RuntimeError("input manifest lacks 13 paired Archive/backup guards")
    for name, item in users.items():
        found = [e for e in entries(image)
                 if e.header == int(item["archive_header_vma"], 16)
                 and e.status == 255 and e.length == item["archive_length"]]
        if (len(found) != 1 or
                digest(image[16 + found[0].data:16 + found[0].header + 44]) !=
                item["archive_record_sha256"]):
            raise RuntimeError(f"guest user record {name} differs")
        saved = exports[name]
        copies = sorted(backups.glob(f"baseline-{name}-*.bin"))
        if len(copies) != saved["required_copies"]:
            raise RuntimeError(f"{name} backup copy count differs")
        for path in copies:
            raw = path.read_bytes()
            if len(raw) != saved["bytes"] or digest(raw) != saved["sha256"]:
                raise RuntimeError(f"{name} backup SHA-256 differs")


def expected_bytes(stage: dict, package: Path) -> bytes:
    group = stage["group"]
    name = "GCFIXD" if group == "d" else "GCFIXE"
    if stage["label"] == "data":
        data = (package / group / f"{name}.data.bin").read_bytes()
        index = stage["index"]
        return data[index * 256:(index + 1) * 256]
    if stage["label"] in ("header-tail", "header-magic"):
        header = (package / group / f"{name}.header.bin").read_bytes()
        return header[4:] if stage["label"] == "header-tail" else header[:4]
    if stage["label"] == "retire-old-GCFIXB":
        return b"\0"
    raise RuntimeError(f"unsupported stage {stage['id']}")


def stage_complete(image: bytes, stage: dict, package: Path) -> bool:
    target = int(stage["target_vma"], 16)
    wanted = expected_bytes(stage, package)
    return image[16 + target:16 + target + len(wanted)] == wanted


def verified_prefix(output: Path, image: bytes, package: Path,
                    manifest: dict, source_sha: str, zip_sha: str) -> int:
    init = json.loads((output / "init.json").read_text())
    if init != {"format": FORMAT, "source_sha256": source_sha,
                "package_zip_sha256": zip_sha}:
        raise RuntimeError("resume input or package differs")
    previous = source_sha
    count = 0
    for position, stage in enumerate(manifest["stages"]):
        folder = output / "steps" / f"{position:03d}-{stage['id'].replace(':', '-')}"
        if not folder.exists():
            break
        claim_file, complete_file = folder / "claim.json", folder / "complete.json"
        if not claim_file.is_file() or not complete_file.is_file():
            raise RuntimeError(f"{stage['id']} has an incomplete one-use claim")
        claim = json.loads(claim_file.read_text())
        complete = json.loads(complete_file.read_text())
        if (claim != {"stage_id": stage["id"], "before_sha256": previous,
                      "program_sha256": stage["program_sha256"],
                      "package_zip_sha256": zip_sha} or
                complete.get("claim_sha256") != digest(claim_file.read_bytes()) or
                complete.get("stage_id") != stage["id"] or
                complete.get("target_sha256") != digest(expected_bytes(stage, package)) or
                not stage_complete(image, stage, package)):
            raise RuntimeError(f"completed {stage['id']} certificate differs")
        previous = complete["after_sha256"]
        count += 1
    if count < len(manifest["stages"]):
        later = output / "steps" / f"{count + 1:03d}-{manifest['stages'][count + 1]['id'].replace(':', '-')}" \
            if count + 1 < len(manifest["stages"]) else None
        if later is not None and later.exists():
            raise RuntimeError("stage output is out of order")
    if digest(image) != previous:
        raise RuntimeError("working flash differs from last completed stage")
    return count


def run_stage(output: Path, package: Path, flash: Path, position: int,
              stage: dict, zip_sha: str) -> None:
    program = package / stage["program"]
    if digest(program.read_bytes()) != stage["program_sha256"]:
        raise RuntimeError(f"{stage['id']} program hash differs")
    before = flash.read_bytes()
    target = int(stage["target_vma"], 16)
    wanted = expected_bytes(stage, package)
    if len(wanted) != stage["bytes"] or \
            before[16 + target:16 + target + len(wanted)] != b"\xff" * len(wanted):
        raise RuntimeError(f"{stage['id']} target is not erased")
    folder = output / "steps" / f"{position:03d}-{stage['id'].replace(':', '-')}"
    folder.mkdir(parents=True, exist_ok=False)
    claim = {"stage_id": stage["id"], "before_sha256": digest(before),
             "program_sha256": stage["program_sha256"],
             "package_zip_sha256": zip_sha}
    write_once(folder / "claim.json", claim)
    sent = folder / "sent.state"
    run(folder / "send.txt", str(SENDER), str(BUNDLE), str(flash),
        str(program), "INSTALL", str(sent))
    if flash.read_bytes()[PERSISTENT] != before[PERSISTENT]:
        raise RuntimeError(f"{stage['id']} transfer changed persistent flash")
    screen = folder / "result.png"
    report = run(folder / "run.txt", str(CLI), "run", str(BUNDLE),
                 "--flash-file", str(flash), "--load-state", str(sent),
                 "--keys", PYTHON_KEYS, "--max-cycles", "650000000",
                 "--screenshot", str(screen))
    after = flash.read_bytes()
    lo, hi = 16 + target, 16 + target + len(wanted)
    if ("resets: 0 " not in report or digest(screen.read_bytes()) != NATIVE42_SHA or
            after[lo:hi] != wanted or before[lo:hi] == after[lo:hi] or
            before[PERSISTENT.start:lo] != after[PERSISTENT.start:lo] or
            before[hi:PERSISTENT.stop] != after[hi:PERSISTENT.stop]):
        raise RuntimeError(f"{stage['id']} failed or escaped its target; claim remains")
    write_once(folder / "complete.json", {
        "stage_id": stage["id"],
        "claim_sha256": digest((folder / "claim.json").read_bytes()),
        "after_sha256": digest(after),
        "target_sha256": digest(wanted),
        "screen_sha256": digest(screen.read_bytes())})


def materialize_grouped(package: Path, manifest: dict) -> Path:
    folder = package / "followup/bundle"
    grouped = {"old_name": "GCFIXE", "modules": []}
    for module in manifest["followup"]["modules"]:
        grouped["modules"].append({
            "name": module["name"], "file": str(package / module["program"]),
            "program_sha256": module["program_sha256"],
            "record_length": module["record_length"],
            "payload_bytes": module["payload_bytes"],
            "payload_fnv": module["payload_fnv"]})
    (folder / "manifest.json").write_text(json.dumps(grouped, indent=2) + "\n")
    return folder


def final_followup(output: Path, package: Path, manifest: dict,
                   image: bytes, zip_sha: str) -> dict:
    d = [e for e in entries(image) if e.name == "GCFIXD" and e.status == 255]
    e = [e for e in entries(image) if e.name == "GCFIXE" and e.status == 255]
    if len(d) != 1 or len(e) != 1 or len(entries(image)) != 16:
        raise RuntimeError("final follow-up requires active D and E")
    folder = output / "followup"
    if folder.exists():
        claim = folder / "claim.json"
        complete = folder / "complete.json"
        if not claim.is_file() or not complete.is_file():
            raise RuntimeError("final callback has incomplete one-use claim")
        saved = json.loads(complete.read_text())
        if (saved.get("claim_sha256") != digest(claim.read_bytes()) or
                saved.get("source_sha256") != digest(image)):
            raise RuntimeError("final callback result differs")
        return saved
    folder.mkdir()
    write_once(folder / "claim.json", {"source_sha256": digest(image),
                                       "package_zip_sha256": zip_sha,
                                       "callback": "GCFIXC"})
    grouped = materialize_grouped(package, manifest)
    process = subprocess.run(("python", str(ROOT / "tools/validate_guest_resident_bundle.py"),
                              str(output / "working.flash"), str(grouped)),
                             cwd=ROOT, capture_output=True, text=True, timeout=900)
    (folder / "guest.txt").write_text(process.stdout + process.stderr)
    if process.returncode:
        raise RuntimeError("GCFIXC guest callback failed; claim remains")
    report = json.loads(process.stdout)
    final = (Path(report["output"]) / "working.flash").read_bytes()
    active_c = [e for e in entries(final) if e.name == "GCFIXC" and e.status == 255]
    active_d = [e for e in entries(final) if e.name == "GCFIXD" and e.status == 255]
    retired_e = [e for e in entries(final) if e.name == "GCFIXE" and e.status == 0]
    if (len(active_c) != 1 or len(active_d) != 1 or len(retired_e) != 1 or
            final[SIGNED] != image[SIGNED] or
            final[16 + d[0].data:16 + d[0].header + 44] !=
            image[16 + d[0].data:16 + d[0].header + 44]):
        raise RuntimeError("GCFIXC activation altered D or signed bytes")
    saved = {"source_sha256": digest(image),
             "claim_sha256": digest((folder / "claim.json").read_bytes()),
             "active_GCFIXC": True, "retired_GCFIXE": True,
             "original_GCFIXD_active": True,
             "guest_evidence_dir": report["output"]}
    write_once(folder / "complete.json", saved)
    return saved


def main(argv: list[str] | None = None) -> dict:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, required=True)
    parser.add_argument("--source-flash", type=Path, required=True)
    parser.add_argument("--backup-dir", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--through", type=int, default=67)
    parser.add_argument("--stop-after-claim", type=int)
    args = parser.parse_args(argv)
    if PHYSICAL_DISPATCH_ENABLED or not 1 <= args.through <= 67:
        raise RuntimeError("physical mode disabled or invalid stage limit")
    audit(BUNDLE)
    zip_path, output = args.package.resolve(), args.output_root.resolve()
    zip_sha = digest(zip_path.read_bytes())
    source = args.source_flash.read_bytes()
    if args.resume:
        if not output.is_dir():
            raise RuntimeError("resume root is missing")
        manifest = verify_package(zip_path)
        verify_inputs(source, args.backup_dir, manifest)
        package = output / "package"
        if not package.is_dir():
            raise RuntimeError("extracted package is missing")
        flash = output / "working.flash"
        image = flash.read_bytes()
        completed = verified_prefix(output, image, package, manifest,
                                    digest(source), zip_sha)
    else:
        if output.exists():
            raise RuntimeError("fresh output root already exists")
        manifest = verify_package(zip_path)
        verify_inputs(source, args.backup_dir, manifest)
        output.mkdir(parents=True)
        package = output / "package"
        extracted = verify_package(zip_path, package)
        if extracted != manifest:
            raise RuntimeError("package changed during extraction")
        write_once(output / "init.json", {"format": FORMAT,
                                          "source_sha256": digest(source),
                                          "package_zip_sha256": zip_sha})
        flash = output / "working.flash"
        flash.write_bytes(source)
        completed = 0
    stages = manifest["stages"]
    for position in range(completed, args.through):
        stage = stages[position]
        if args.stop_after_claim == position:
            folder = output / "steps" / f"{position:03d}-{stage['id'].replace(':', '-')}"
            folder.mkdir(parents=True, exist_ok=False)
            write_once(folder / "claim.json", {
                "stage_id": stage["id"], "before_sha256": digest(flash.read_bytes()),
                "program_sha256": stage["program_sha256"],
                "package_zip_sha256": zip_sha})
            raise RuntimeError(f"stopped after durable {stage['id']} claim")
        run_stage(output, package, flash, position, stage, zip_sha)
    if args.through < len(stages):
        result = {"status": "PAUSED", "completed_stages": args.through,
                  "next_stage": stages[args.through]["id"],
                  "output_root": str(output), "physical_dispatch_enabled": False}
    else:
        final = flash.read_bytes()
        callback = final_followup(output, package, manifest, final, zip_sha)
        result = {"status": "COMPLETE", "completed_stages": len(stages),
                  "callback": callback, "output_root": str(output),
                  "physical_dispatch_enabled": False}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    main()
