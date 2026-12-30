"""Rebuild and verify measured v5 stages from local emulator flash inputs.

This does not connect to a calculator or replace the pinned installer package.
The source and donor flashes are user-supplied, ignored build inputs.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT
from build_resident_distinct_upgrade import build as build_distinct
from build_resident_upgrade import build as build_base


SOURCE_SHA256 = "1e176a068dbcacd6e1b1117587823f5301b70b671ae38123df328cdac7c6c7eb"
DONOR_SHA256 = "27e621f9c9bc13bf1b1ad10242deb49a15fa0a9a0cb182973bbfed93f3df7a73"
BASE_DATA_SHA256 = "4f86ad6d5166ac74f4e03bd04d75714db86378d351d53595b02099c181b64f3a"
BASE_HEADER_SHA256 = "05e2eee14d5bd943d7c9f71b3c2b70a738e7ce9000d1edc4a86568f2be81304a"
BASE_STAGES_SHA256 = "c287a1c5a43f62d441f275ebd86bea47bc1f3bb6ff5cf1548e5b4437b2049aa4"
DATA_SHA256 = "2e6c9576fe55e867205272c892ec424f83224a5d1b60ff51b5976654454d0007"
HEADER_SHA256 = "c4f8e2c08a7ae07ddafceee0d5eca80a79ff5b05e5b09b5bd89b2b717546d5dc"
STAGES_SHA256 = "b222422418f908fb9c875556c86b2f1f107cdab9e811460164c56b65d64061bd"
RELOCATION = {"runner_bytes": 736, "exec_ram": "0x20173000",
              "previous_slot_sha256":
              "60a17d81cbeb74493ae0417f5e76295a45edca1c1bc832aae56ea04818df82a0"}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_input(path: Path, expected: str, label: str) -> None:
    if not path.is_file() or sha256(path) != expected:
        raise RuntimeError(f"{label} flash differs from the measured v5 input")


def stage_digest(package: Path, manifest: dict, count: int) -> str:
    stages = manifest["stages"]
    if (len(stages) != count or len({s["index"] for s in stages}) != count or
            [s["index"] for s in stages] != sorted(s["index"] for s in stages) or
            [s["index"] for s in stages[-3:]] != [48, 49, 50]):
        raise RuntimeError("v5 stage sequence differs")
    combined = hashlib.sha256()
    for stage in stages:
        program = package / Path(stage["program"].replace("\\", "/")).name
        data = program.read_bytes()
        if hashlib.sha256(data).hexdigest() != stage["program_sha256"]:
            raise RuntimeError(f"stage {stage['index']} differs from manifest")
        combined.update(len(data).to_bytes(8, "little"))
        combined.update(data)
    return combined.hexdigest()


def check_base(base_dir: Path) -> None:
    """Validate either an existing base or the newly rebuilt one."""
    base = json.loads((base_dir / "manifest.json").read_text(encoding="utf-8"))
    if (base.get("source_flash_sha256") != SOURCE_SHA256 or
            base.get("donor_flash_sha256") != DONOR_SHA256 or
            base.get("target_data_sha256") != BASE_DATA_SHA256 or
            base.get("target_header_sha256") != BASE_HEADER_SHA256 or
            sha256(base_dir / "GCFIXB.data.bin") != BASE_DATA_SHA256 or
            sha256(base_dir / "GCFIXB.header.bin") != BASE_HEADER_SHA256 or
            stage_digest(base_dir, base, 42) != BASE_STAGES_SHA256):
        raise RuntimeError("base package differs from measured v5 input")


def rebuild(source: Path, donor: Path | None, base_dir: Path | None,
            output: Path) -> dict:
    # Reject all wrong inputs before the builder creates files.
    check_input(source, SOURCE_SHA256, "source")
    if donor is not None:
        check_input(donor, DONOR_SHA256, "donor")
    elif base_dir is not None:
        check_base(base_dir)
    else:
        raise ValueError("provide donor flash or base package")
    if output.exists():
        raise RuntimeError(f"output already exists: {output}")
    if donor is not None:
        base_dir = output / "base"
        build_base(source, donor, base_dir, legacy_runner=True)
        check_base(base_dir)
    assert base_dir is not None
    candidate_dir = output / "candidate"
    candidate = build_distinct(source, base_dir, candidate_dir,
                               relocate_evop=True)
    digest = stage_digest(candidate_dir, candidate, 41)
    if (candidate["source_flash_sha256"] != SOURCE_SHA256 or
            candidate["target_name"] != "GCFIXD" or
            candidate["target_data_vma"] != 16505064 or
            candidate["target_header_vma"] != 16517352 or
            candidate["evop_relocation"] != RELOCATION or
            sha256(candidate_dir / "GCFIXD.data.bin") != DATA_SHA256 or
            sha256(candidate_dir / "GCFIXD.header.bin") != HEADER_SHA256 or
            digest != STAGES_SHA256):
        raise RuntimeError("recreated v5 record or stages differ from pinned bytes")
    return {"source_sha256": SOURCE_SHA256, "base_donor_sha256": DONOR_SHA256,
            "data_sha256": DATA_SHA256, "header_sha256": HEADER_SHA256,
            "stages_sha256": digest, "stages": len(candidate["stages"]),
            "output": str(output), "scope": "offline emulator-stage rebuild only"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    base = parser.add_mutually_exclusive_group(required=True)
    base.add_argument("--donor", type=Path,
                      help="measured 12 KiB donor flash; rebuild the base")
    base.add_argument("--base-dir", type=Path,
                      help="reuse a measured base package")
    parser.add_argument("--output-dir", type=Path,
                        help="keep rebuilt files here; must not already exist")
    args = parser.parse_args()
    if args.output_dir:
        result = rebuild(args.source, args.donor, args.base_dir, args.output_dir)
    else:
        (ROOT / ".build").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="resident-v5-rebuild-",
                                         dir=ROOT / ".build") as temporary:
            result = rebuild(args.source, args.donor, args.base_dir,
                             Path(temporary) / "work")
            result["output"] = "removed after verification"
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
