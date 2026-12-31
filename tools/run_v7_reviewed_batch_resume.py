"""Read-only reviewed-stage planner and disposable one-stage guest resume.

Physical batch mode is deliberately disabled. Each physical certificate needs
an independent reviewed hash before the planner can advance to another stage.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import importlib
import json
from pathlib import Path
from typing import Callable

from audit_launcher_registry import ROOT
import run_v7_after_gd12_offline as offline
import run_v7_data_stage_entry_core as core
import run_resident_v7_usb as v7


PHYSICAL_BATCH_ENABLED = False
FIRST_STAGE = 17
LAST_STAGE = 47


@dataclass(frozen=True)
class Decision:
    stage: int
    status: str
    detail: str
    reviewed: tuple[int, ...] = ()


def load_config(stage: int):
    try:
        wrapper = importlib.import_module(f"run_gd{stage:02d}_physical_entry")
    except ModuleNotFoundError as exc:
        if exc.name == f"run_gd{stage:02d}_physical_entry":
            return None
        raise
    return wrapper.CONFIG


def packaged_data(stage: int) -> bool:
    item = v7.package()["by_index"].get(stage)
    return bool(item and item.get("label") == "data" and item.get("bytes") == 256)


def plan(start: int = FIRST_STAGE, stop: int = LAST_STAGE, *,
         config_for: Callable = load_config,
         packaged: Callable = packaged_data,
         reviewed_hashes: dict[int, str] | None = None,
         verify_ready: Callable = core.verify_gate,
         verify_completed: Callable = offline.reviewed_parent) -> Decision:
    """Find one safe next stage; never derive a review pin from new output."""
    if not FIRST_STAGE <= start <= stop <= LAST_STAGE:
        raise RuntimeError("batch scope must be GD17 through GD47")
    reviewed_hashes = (offline.REVIEWED_PARENT_SHA256 if reviewed_hashes is None
                       else reviewed_hashes)
    completed: list[int] = []
    for stage in range(start, stop + 1):
        if not packaged(stage):
            return Decision(stage, "UNPACKAGED", "no 256-byte data writer in package",
                            tuple(completed))
        config = config_for(stage)
        if config is None:
            return Decision(stage, "MISSING_WRAPPER", "reviewed stage wrapper is absent",
                            tuple(completed))
        if (config.stage != stage or
                (config_for is load_config and
                 config.output != offline.stage_output(stage))):
            return Decision(stage, "BAD_CONFIG", "stage number or fixed output differs",
                            tuple(completed))
        boundary = config.output / "boundary.json"
        claim = config.output / "claim.json"
        marker = config.output / "evidence/stage-marker.json"
        output_exists, lock_exists = config.output.exists(), config.entry_lock.exists()
        if output_exists or lock_exists:
            if not (output_exists and lock_exists and boundary.is_file() and
                    claim.is_file() and marker.is_file()):
                return Decision(stage, "AMBIGUOUS", "one-use output or claim is incomplete",
                                tuple(completed))
            expected = reviewed_hashes.get(stage + 1)
            if expected is None:
                return Decision(stage, "AWAIT_REVIEW", "completed boundary lacks an independent pin",
                                tuple(completed))
            if core.digest(boundary) != expected:
                return Decision(stage, "BAD_CERTIFICATE", "boundary hash differs from review",
                                tuple(completed))
            try:
                checked = verify_completed(stage + 1)
            except (RuntimeError, OSError, ValueError) as exc:
                return Decision(stage, "BAD_CERTIFICATE", str(exc), tuple(completed))
            if checked.get("sha256") != expected:
                return Decision(stage, "BAD_CERTIFICATE", "reviewed chain result differs",
                                tuple(completed))
            completed.append(stage)
            continue
        try:
            verify_ready(config)
        except (RuntimeError, OSError, ValueError) as exc:
            return Decision(stage, "NOT_READY", str(exc), tuple(completed))
        return Decision(stage, "READY", "one reviewed stage may be attempted",
                        tuple(completed))
    return Decision(stop, "COMPLETE", "all selected reviewed stages are complete",
                    tuple(completed))


def resume_one_guest(decision: Decision, config: core.StageConfig, output: Path,
                     backend_factory: Callable) -> dict:
    """Exercise exactly one reviewed stage through the frozen guest core."""
    if (decision.status != "READY" or decision.stage != config.stage or
            not output.resolve().is_relative_to((ROOT / ".build").resolve()) or
            output == config.output or output.exists()):
        raise RuntimeError("guest resume requires one fresh READY stage in .build")
    result = core.enter_once(config, port="GUEST-NO-PORT", arm_token=config.token,
                             output=output, backend_factory=backend_factory,
                             testing_guest=True)
    boundary = output / "boundary.json"
    claim = output / "claim.json"
    marker = output / "evidence/stage-marker.json"
    if (not all(p.is_file() for p in (boundary, claim, marker)) or
            result.get("stage") != config.stage or
            result.get("GDNEXT") != config.stage + 65 or
            result.get("archive_exports") != 13):
        raise RuntimeError("guest stage did not complete its reviewed boundary shape")
    return {"stage": config.stage, "status": "AWAIT_REVIEW",
            "boundary_sha256": core.digest(boundary),
            "detail": "one stage complete; no next writer is started"}


def run_physical_batch(*_args, **_kwargs) -> None:
    raise RuntimeError("physical batch writer is disabled; use one reviewed stage entry")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=int, default=FIRST_STAGE)
    parser.add_argument("--stop", type=int, default=LAST_STAGE)
    args = parser.parse_args(argv)
    print(json.dumps({"physical_batch_enabled": PHYSICAL_BATCH_ENABLED,
                      "decision": asdict(plan(args.start, args.stop))}, indent=2))


if __name__ == "__main__":
    main()
