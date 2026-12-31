"""Disabled physical-dispatch design for the corrected-content D/E bundle.

Only a disposable fake transport may execute one stage. Every stage gets a
separate durable claim and certificate; completion never authorizes its own
successor. This module has no USB or serial backend.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
from typing import Protocol
import zipfile

from audit_launcher_registry import ROOT
from run_v7_gd17_transfer_guest import verify_package


PHYSICAL_DISPATCH_ENABLED = False
GD19_BOUNDARY_SHA = "362d364ca6604894b93abd94a476229db555fc11199ad04146e74ebcbf4a342a"
PACKAGE_SHA = "820810369b5b98cedad31848e047954ce655205349e489bd7f6ea7d282487e77"
GD19_PATH = ROOT / ".build/usb-control/v7-data-after-gd12-2026-12-30-a/GD19"
PACKAGE_PATH = ROOT / ".build/v7-gd17-dual-transfer-v1.zip"
BASELINE_NAMES = ("APPIMG", "EVCAPP", "ICOAPP", "EzDcSave", "TI_DRAW", "TI_IMAGE",
                  *(f"Image{index}" for index in range(1, 8)))


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def create_once(path: Path, item: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        json.dump(item, stream, sort_keys=True, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())


def read_bundle(package: Path = PACKAGE_PATH, boundary: Path = GD19_PATH / "boundary.json") -> dict:
    if sha(package.read_bytes()) != PACKAGE_SHA:
        raise RuntimeError("corrected-content package hash differs")
    manifest = verify_package(package)
    if sha(boundary.read_bytes()) != GD19_BOUNDARY_SHA:
        raise RuntimeError("audited GD19 physical boundary differs")
    certificate = json.loads(boundary.read_text())
    stage19 = next(s for s in manifest["stages"] if s["id"] == "d:19")
    if (certificate.get("stage") != 19 or certificate.get("GDNEXT") != 84 or
            certificate.get("writer_sha256") != stage19["program_sha256"] or
            certificate.get("archive_exports") != 13):
        raise RuntimeError("GD19 boundary does not bind bundle d:19")
    return manifest


def physical_baselines(manifest: dict, evidence: Path = GD19_PATH / "evidence") -> dict[str, bytes]:
    expected = manifest["input"]["physical_backup_exports"]
    if set(expected) != set(BASELINE_NAMES):
        raise RuntimeError("bundle lacks exactly 13 saved physical variables")
    result = {}
    for name in BASELINE_NAMES:
        copies = sorted(evidence.glob(f"baseline-{name}-*.bin"))
        pin = expected[name]
        if len(copies) != 3 or pin["required_copies"] != 3:
            raise RuntimeError(f"physical {name} does not have three saved exports")
        values = [p.read_bytes() for p in copies]
        if any(len(x) != pin["bytes"] or sha(x) != pin["sha256"] for x in values):
            raise RuntimeError(f"physical {name} export differs from saved baseline")
        result[name] = values[0]
    return result


def remaining_stages(manifest: dict) -> list[dict]:
    stages = manifest["stages"]
    ids = [s["id"] for s in stages]
    if len(stages) != 67 or ids[:2] != ["d:18", "d:19"]:
        raise RuntimeError("bundle order differs from audited GD19 boundary")
    return stages[2:]


def reviewed_guard(stage: dict) -> bool:
    # Existing physical source-derived GDBK/GDNEXT guards cover these D data
    # blocks. D record activation/retirement and E need their own probes.
    return (stage["group"] == "d" and stage["label"] == "data" and
            stage["index"] in {*range(20, 27), *range(32, 43)})


def batch_descriptors(manifest: dict) -> list[dict]:
    return [{"id": stage["id"], "group": stage["group"],
             "label": stage["label"], "target_vma": stage["target_vma"],
             "bytes": stage["bytes"], "program_sha256": stage["program_sha256"],
             "guard": ("REVIEWED_FAKE_MODEL" if reviewed_guard(stage)
                       else "UNREVIEWED_STOP")}
            for stage in remaining_stages(manifest)]


def stage_folder(root: Path, ordinal: int, stage: dict) -> Path:
    return root / f"{ordinal:03d}-{stage['id'].replace(':', '-')}"


def existing_physical_claim(stage: dict) -> bool:
    if stage["group"] != "d" or stage["label"] != "data":
        return False
    index = stage["index"]
    return ((GD19_PATH.parent / f"GD{index:02d}").exists() or
            (ROOT / ".build/usb-control" /
             f"GD{index:02d}-after-GD{index-1:02d}-one-use-entry-lock.json").exists())


def plan(root: Path, reviewed: dict[str, str], *, package: Path = PACKAGE_PATH,
         boundary: Path = GD19_PATH / "boundary.json",
         evidence: Path = GD19_PATH / "evidence") -> dict:
    manifest = read_bundle(package, boundary)
    physical_baselines(manifest, evidence)
    stages = remaining_stages(manifest)
    parent_sha = GD19_BOUNDARY_SHA
    completed = []
    for ordinal, stage in enumerate(stages):
        folder = stage_folder(root, ordinal, stage)
        claim, done = folder / "claim.json", folder / "complete.json"
        if folder.exists():
            if not claim.is_file() or not done.is_file():
                return {"status": "AMBIGUOUS", "stage": stage["id"],
                        "completed": completed, "physical_dispatch_enabled": False}
            receipt = json.loads(done.read_text())
            certificate_sha = sha(done.read_bytes())
            expected = manifest["input"]["physical_backup_exports"]
            expected_exports = {n: expected[n]["sha256"] for n in expected}
            if (receipt.get("stage") != stage["id"] or
                    receipt.get("parent_sha256") != parent_sha or
                    receipt.get("claim_sha256") != sha(claim.read_bytes()) or
                    receipt.get("bundle_sha256") != PACKAGE_SHA or
                    receipt.get("post_exports") != expected_exports or
                    receipt.get("next_status") != stage["index"] + 65):
                return {"status": "BAD_CERTIFICATE", "stage": stage["id"],
                        "completed": completed, "physical_dispatch_enabled": False}
            if reviewed.get(stage["id"]) != certificate_sha:
                return {"status": "AWAIT_REVIEW", "stage": stage["id"],
                        "certificate_sha256": certificate_sha,
                        "completed": completed, "physical_dispatch_enabled": False}
            parent_sha = certificate_sha
            completed.append(stage["id"])
            continue
        if existing_physical_claim(stage):
            return {"status": "EXISTING_PHYSICAL_CLAIM", "stage": stage["id"],
                    "completed": completed, "physical_dispatch_enabled": False}
        if not reviewed_guard(stage):
            return {"status": "UNREVIEWED_GUARD", "stage": stage["id"],
                    "completed": completed, "physical_dispatch_enabled": False}
        return {"status": "READY_FAKE_ONLY", "stage": stage["id"],
                "ordinal": ordinal, "parent_sha256": parent_sha,
                "completed": completed, "physical_dispatch_enabled": False}
    return {"status": "AWAIT_FOLLOWUP_REVIEW", "completed": completed,
            "physical_dispatch_enabled": False}


class FakeOnlyTransport(Protocol):
    fake_only: bool
    def identity_sha256(self) -> str: ...
    def ram_python_names(self) -> list[str]: ...
    def export_all(self) -> dict[str, bytes]: ...
    def status(self) -> int: ...
    def block_erased(self, stage: dict) -> bool: ...
    def block_sha256(self, stage: dict) -> str: ...
    def writer(self, stage: dict, program: bytes, expected: bytes) -> int: ...


def check_exports(transport: FakeOnlyTransport, baseline: dict[str, bytes]) -> dict[str, str]:
    fresh = transport.export_all()
    if set(fresh) != set(baseline) or any(fresh[n] != baseline[n] for n in baseline):
        raise RuntimeError("fresh 13-variable export differs from physical baseline")
    return {n: sha(fresh[n]) for n in sorted(fresh)}


def execute_one_fake(root: Path, transport: FakeOnlyTransport, reviewed: dict[str, str],
                     package: Path = PACKAGE_PATH) -> dict:
    """One fake stage only; deliberately no physical transport argument."""
    if PHYSICAL_DISPATCH_ENABLED or getattr(transport, "fake_only", False) is not True:
        raise RuntimeError("physical dispatch remains disabled")
    decision = plan(root, reviewed, package=package)
    if decision["status"] != "READY_FAKE_ONLY":
        raise RuntimeError(f"stage is not ready: {decision['status']}")
    manifest = read_bundle(package)
    baseline = physical_baselines(manifest)
    stage = remaining_stages(manifest)[decision["ordinal"]]
    if (transport.identity_sha256() != json.loads(
            (GD19_PATH / "boundary.json").read_text())["device_identity_sha256"] or
            transport.ram_python_names() or transport.status() != stage["index"] + 64 or
            not transport.block_erased(stage) or
            transport.block_sha256(stage) != sha(b"\xff" * stage["bytes"])):
        raise RuntimeError("identity, RAM, status, or target probe differs")
    first = check_exports(transport, baseline)
    if transport.ram_python_names() or check_exports(transport, baseline) != first:
        raise RuntimeError("prewriter RAM or backup export changed")
    ordinal = decision["ordinal"]
    folder = stage_folder(root, ordinal, stage)
    folder.mkdir(parents=True, exist_ok=False)
    create_once(folder / "entry-lock.json", {"stage": stage["id"],
              "parent_sha256": decision["parent_sha256"], "bundle_sha256": PACKAGE_SHA})
    create_once(folder / "claim.json", {"stage": stage["id"],
              "parent_sha256": decision["parent_sha256"], "bundle_sha256": PACKAGE_SHA,
              "program_sha256": stage["program_sha256"], "pre_exports": first})
    # Any exception after claim leaves the stage ambiguous. Never replay it.
    with zipfile.ZipFile(package) as archive:
        program = archive.read(stage["program"])
        data = archive.read(f"{stage['group']}/GCFIXD.data.bin")
    wanted = data[stage["index"] * 256:(stage["index"] + 1) * 256]
    if sha(program) != stage["program_sha256"] or len(wanted) != stage["bytes"]:
        raise RuntimeError("packaged stage program or target bytes differ")
    if transport.writer(stage, program, wanted) != 42:
        raise RuntimeError("fake writer result differs; claim remains")
    if (transport.block_sha256(stage) != sha(wanted) or
            transport.status() != stage["index"] + 65 or
            transport.ram_python_names() or
            check_exports(transport, baseline) != first):
        raise RuntimeError("postwriter status, RAM, or 13 exports differ; claim remains")
    create_once(folder / "complete.json", {"stage": stage["id"],
                "parent_sha256": decision["parent_sha256"],
                "bundle_sha256": PACKAGE_SHA,
                "claim_sha256": sha((folder / "claim.json").read_bytes()),
                "target_sha256": sha(wanted), "post_exports": first,
                "next_status": stage["index"] + 65})
    return plan(root, reviewed, package=package)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--claims-root", type=Path)
    parser.add_argument("--reviewed-json", type=Path)
    args = parser.parse_args(argv)
    reviewed = json.loads(args.reviewed_json.read_text()) if args.reviewed_json else {}
    root = args.claims_root or ROOT / ".build/v7-gd19-dual-physical-candidate-unused"
    manifest = read_bundle()
    physical_baselines(manifest)
    print(json.dumps({"physical_dispatch_enabled": PHYSICAL_DISPATCH_ENABLED,
                      "remaining_stages": batch_descriptors(manifest),
                      "next_decision": plan(root, reviewed)}, indent=2))


if __name__ == "__main__":
    main()
