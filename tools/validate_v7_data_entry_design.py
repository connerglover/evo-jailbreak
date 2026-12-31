"""Read-only review gate for a future one-stage GD14–47 physical entry.

No USB adapter, port argument, writer, or claim creation exists in this file.
Only independently reviewed predecessor and artifact hashes can be listed.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from audit_launcher_registry import ROOT
import run_gd11_recovery_candidate as original
import run_v7_after_gd12_offline as offline


REVIEWED = {
    14: {"parent": "59173ac4f2808a02d4030e7a6234ecb5f3f058e142fb97dd263ed30890febb5a",
         "probe": "3e9f6ccc51e2f4994323d56059cd168b32dd3c68dddb8f932e44018737777eb3",
         "writer": "2636b9f85df3daa91f28c8d8cd98d96f42149123d8cf262ca27726bf1d704343"},
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def paths(index: int) -> tuple[Path, Path, Path, Path]:
    output = offline.stage_output(index)
    lock = original.BASE / f"GD{index:02d}-after-GD{index-1:02d}-one-use-entry-lock.json"
    return output, output / "claim.json", output / "evidence/stage-marker.json", lock


def plan(index: int) -> dict:
    if index < 14 or index > 47 or index not in REVIEWED:
        raise RuntimeError("GD stage has no independently reviewed predecessor pin")
    pin = REVIEWED[index]
    if offline.REVIEWED_PARENT_SHA256.get(index) != pin["parent"]:
        raise RuntimeError("offline parent review pin differs")
    parent = offline.reviewed_parent(index)
    artifact = offline.artifacts(index)
    if (parent["sha256"] != pin["parent"] or
            artifact["probe_sha256"] != pin["probe"] or
            artifact["writer_sha256"] != pin["writer"] or
            sha(artifact["probe"]) != pin["probe"] or
            sha(artifact["writer"]) != pin["writer"]):
        raise RuntimeError("reviewed parent or source-generated GD artifacts differ")
    output, claim, marker, lock = paths(index)
    if output.exists() or claim.exists() or marker.exists() or lock.exists():
        raise RuntimeError("fixed GD entry or one-use evidence already exists")
    return {"stage": index, "parent_sha256": pin["parent"],
            "probe_sha256": pin["probe"], "writer_sha256": pin["writer"],
            "GDNEXT_preflight": index + 64, "GDBLOCK_preflight": 42,
            "GDNEXT_postflight": index + 65,
            "fixed_output": str(output), "fixed_entry_lock": str(lock),
            "physical_entry_enabled": False}


def main() -> dict:
    first = plan(14)
    refused = []
    for index in (13, 15, 47, 48):
        try:
            plan(index)
        except RuntimeError:
            refused.append(index)
        else:
            raise RuntimeError(f"unreviewed GD{index:02d} was accepted")
    original_pin = REVIEWED[14]["parent"]
    try:
        REVIEWED[14]["parent"] = "0" * 64
        try:
            plan(14)
        except RuntimeError:
            pass
        else:
            raise RuntimeError("wrong GD13 boundary was accepted")
    finally:
        REVIEWED[14]["parent"] = original_pin
    if plan(14) != first:
        raise RuntimeError("read-only GD14 plan changed after negative controls")
    return {"scope": "read-only design gate; no port, writer, or claim creation",
            "reviewed": [first], "unreviewed_stages_refused": refused,
            "wrong_parent_refused": True}


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
