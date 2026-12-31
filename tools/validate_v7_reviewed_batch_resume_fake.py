"""No-port refusal and review-gate controls for stage-indexed resume."""

from __future__ import annotations

from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
from unittest.mock import patch

from audit_launcher_registry import ROOT
import run_v7_reviewed_batch_resume as batch


def main() -> dict:
    base = Path(tempfile.mkdtemp(prefix="reviewed-batch-fake-", dir=ROOT / ".build"))
    views = {n: SimpleNamespace(stage=n, output=base / f"GD{n:02d}",
                                entry_lock=base / f"GD{n:02d}-lock") for n in (17, 18)}
    config_for = views.get
    packaged = lambda n: n <= 42
    checks = []

    def ready(config):
        checks.append(config.stage)
        if config.output.exists() or config.entry_lock.exists():
            raise RuntimeError("one-use path exists")

    options = {"config_for": config_for, "packaged": packaged,
               "verify_ready": ready, "reviewed_hashes": {},
               "verify_completed": lambda n: {"sha256": "unexpected"}}
    first = batch.plan(17, 18, **options)
    if first.status != "READY" or first.stage != 17 or checks != [17]:
        raise RuntimeError("first reviewed stage was not selected")
    if batch.plan(17, 18, **{**options, "packaged": lambda n: False}).status != "UNPACKAGED":
        raise RuntimeError("missing packaged data stage was accepted")
    if batch.plan(17, 18, **{**options, "config_for": lambda n: None}).status != "MISSING_WRAPPER":
        raise RuntimeError("missing reviewed wrapper was accepted")
    if batch.plan(17, 18, **{**options, "verify_ready": lambda c: (_ for _ in ()).throw(
            RuntimeError("bad parent"))}).status != "NOT_READY":
        raise RuntimeError("unreviewed parent was accepted")
    try:
        batch.run_physical_batch()
    except RuntimeError as exc:
        if "disabled" not in str(exc):
            raise
    else:
        raise RuntimeError("physical batch writer was enabled")

    view = views[17]
    view.output.mkdir()
    view.entry_lock.write_text("one use\n")
    if batch.plan(17, 18, **options).status != "AMBIGUOUS":
        raise RuntimeError("partial one-use output was accepted")
    (view.output / "evidence").mkdir()
    for name in ("claim.json", "boundary.json", "evidence/stage-marker.json"):
        (view.output / name).write_text("{}\n")
    actual = hashlib.sha256((view.output / "boundary.json").read_bytes()).hexdigest()
    if batch.plan(17, 18, **options).status != "AWAIT_REVIEW":
        raise RuntimeError("new boundary advanced without independent pin")
    if batch.plan(17, 18, **{**options, "reviewed_hashes": {18: "bad"}}).status != "BAD_CERTIFICATE":
        raise RuntimeError("wrong boundary hash was accepted")
    pinned = {**options, "reviewed_hashes": {18: actual}}
    if batch.plan(17, 18, **pinned).status != "BAD_CERTIFICATE":
        raise RuntimeError("wrong chain verification was accepted")
    pinned["verify_completed"] = lambda n: {"sha256": actual}
    next_stage = batch.plan(17, 18, **pinned)
    if next_stage.status != "READY" or next_stage.stage != 18 or next_stage.reviewed != (17,):
        raise RuntimeError("reviewed prior boundary did not permit next stage")
    (view.output / "claim.json").unlink()
    if batch.plan(17, 18, **pinned).status != "AMBIGUOUS":
        raise RuntimeError("deleted claim bypassed one-use boundary")
    (view.output / "claim.json").write_text("{}\n")
    view.entry_lock.unlink()
    if batch.plan(17, 18, **pinned).status != "AMBIGUOUS":
        raise RuntimeError("deleted lock bypassed one-use boundary")

    # A disposable guest attempt never starts the following stage by itself.
    guest = base / "one-guest"
    fake_config = SimpleNamespace(stage=18, output=base / "physical-fixed",
                                  token="fake-token")
    calls = []

    def fake_enter(config, **kwargs):
        calls.append(kwargs)
        out = kwargs["output"]
        (out / "evidence").mkdir(parents=True)
        for name in ("claim.json", "boundary.json", "evidence/stage-marker.json"):
            (out / name).write_text("{}\n")
        return {"stage": 18, "GDNEXT": 83, "archive_exports": 13}

    with patch.object(batch.core, "enter_once", fake_enter):
        stopped = batch.resume_one_guest(next_stage, fake_config, guest, lambda *_: None)
    if (stopped["status"] != "AWAIT_REVIEW" or len(calls) != 1 or
            calls[0]["testing_guest"] is not True or
            calls[0]["port"] != "GUEST-NO-PORT"):
        raise RuntimeError("guest batch did not stop after one stage")
    try:
        batch.resume_one_guest(next_stage, fake_config, guest, lambda *_: None)
    except RuntimeError:
        pass
    else:
        raise RuntimeError("guest output replay was accepted")
    status = io.StringIO()
    with redirect_stdout(status):
        batch.main(["--start", "17", "--stop", "17"])
    reported = json.loads(status.getvalue())
    if reported["physical_batch_enabled"] is not False:
        raise RuntimeError("no-port batch status misreported physical flag")
    return {"scope": "stage-indexed fake planning; no COM4",
            "first_stage": first.status, "after_review": next_stage.status,
            "unreviewed_partial_deleted_claim_deleted_lock_blocked": True,
            "one_guest_stage_then_review": stopped["status"],
            "physical_batch_enabled": False,
            "evidence": str(base)}


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
