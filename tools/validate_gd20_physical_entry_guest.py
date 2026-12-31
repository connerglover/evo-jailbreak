"""Disposable GD20 entry and refusal controls. Never opens a physical port."""

from __future__ import annotations

from dataclasses import replace
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import tempfile
from unittest.mock import patch

from audit_launcher_registry import ROOT
from validate_resident_v7_desktop_guest import PERSISTENT, SIGNED
from validate_v7_after_gd12_offline import GuestStageBackend
from validate_v7_gd20_after_gd19_offline import SOURCE, SOURCE_SHA256
import run_gd11_recovery_candidate as original
import run_gd11_recovery_physical_candidate as recovery
import run_gd20_physical_entry as entry
import run_v7_after_gd12_offline as offline
import run_v7_reviewed_batch_resume as batch
import run_resident_v7_usb as v7


class GuestEntryBackend(GuestStageBackend):
    def __init__(self, evidence: Path, package: dict, source: Path, *,
                 stale: bool = False, wrong_status: bool = False,
                 ambiguous_writer: bool = False):
        super().__init__(evidence, 20, package, source)
        self.stale = stale
        self.wrong_status = wrong_status
        self.ambiguous_writer = ambiguous_writer
        self.writer_calls = 0

    def observe(self, name: str):
        observed = super().observe(name)
        if self.stale and name == "GDBK20":
            return replace(observed, captured_at=observed.captured_at - 301)
        if self.wrong_status and name == "GDNEXT":
            return replace(observed, value=83)
        return observed

    def writer(self):
        self.writer_calls += 1
        if self.ambiguous_writer:
            raise TimeoutError("ambiguous guest GD20 writer")
        return super().writer()


def forbidden_serial(*_args, **_kwargs):
    raise RuntimeError("GD20 guest attempted physical serial access")


def main() -> dict:
    config = entry.CONFIG
    if not config.physical_entry_enabled or not config.physical_writer_enabled:
        raise RuntimeError("reviewed GD20 physical flags are not armed")
    source = SOURCE.read_bytes()
    if hashlib.sha256(source).hexdigest() != SOURCE_SHA256:
        raise RuntimeError("post-GD19 guest source changed")
    parent_before = entry.core.digest(offline.stage_output(19) / "boundary.json")
    original_before = original.verify_static()
    fixed_before = (config.output.exists(), config.entry_lock.exists())
    entry.core.verify_gate(config)
    package = offline.artifacts(20)
    stage = v7.package()["by_index"][20]
    target = 16 + int(stage["target_vma"], 16)
    wanted = (v7.PACKAGE / "GCFIXD.data.bin").read_bytes()[20 * 256:21 * 256]
    if source[target:target + 256] != b"\xff" * 256 or \
            hashlib.sha256(wanted).hexdigest() != stage["content_sha256"]:
        raise RuntimeError("GD20 guest target is not erased")
    base = Path(tempfile.mkdtemp(prefix="gd20-entry-guest-", dir=ROOT / ".build"))
    fixture = base / "source.flash"
    fixture.write_bytes(source)
    damaged = bytearray(source)
    damaged[target] = 0
    bad_fixture = base / "corrupt-target.flash"
    bad_fixture.write_bytes(damaged)
    used: list[GuestEntryBackend] = []

    def attempt(label: str, *, via_batch: bool = False, corrupt_target: bool = False,
                **options):
        def factory(port: str, evidence: Path, passed_config):
            if port != "GUEST-NO-PORT" or passed_config != config:
                raise RuntimeError("guest factory refused port or stage")
            backend = GuestEntryBackend(evidence, package,
                                        bad_fixture if corrupt_target else fixture,
                                        **options)
            used.append(backend)
            return backend
        if via_batch:
            decision = batch.plan(20, 20, config_for=lambda n: config,
                                  packaged=lambda n: True)
            if decision.status != "READY" or decision.stage != 20:
                raise RuntimeError("GD20 batch planner did not select reviewed stage")
            stopped = batch.resume_one_guest(decision, config, base / label, factory)
            if stopped["status"] != "AWAIT_REVIEW":
                raise RuntimeError("batch failed to stop after GD20")
            return json.loads((base / label / "boundary.json").read_text())
        return entry.core.enter_once(config, port="GUEST-NO-PORT", arm_token=config.token,
                                     output=base / label, backend_factory=factory,
                                     testing_guest=True)

    with (patch.object(recovery, "serial_python", forbidden_serial),
          patch.object(recovery, "ensure_client", forbidden_serial)):
        success = attempt("success", via_batch=True)
        backend = used[-1]
        after = backend.flash.read_bytes()
        if (success.get("GDNEXT") != 85 or backend.writer_calls != 1 or
                after[target:target + 256] != wanted or
                after[PERSISTENT.start:target] != source[PERSISTENT.start:target] or
                after[target + 256:PERSISTENT.stop] != source[target + 256:PERSISTENT.stop] or
                after[SIGNED] != source[SIGNED] or backend.ram_python_names() or
                not (base / "success/claim.json").is_file() or
                not (base / "success/boundary.json").is_file() or
                not all(op in backend.operations for op in
                        ("--list-files", "--keys", "--key", "--screenshot", "--delete-file"))):
            raise RuntimeError("GD20 guest wrote outside its target or lost boundary")
        for label, options in (("stale", {"stale": True}),
                               ("wrong-status", {"wrong_status": True}),
                               ("corrupt-target", {"corrupt_target": True})):
            before = len(used)
            try:
                attempt(label, **options)
            except RuntimeError:
                pass
            else:
                raise RuntimeError(f"{label} reached completion")
            if len(used) != before + 1 or used[-1].writer_calls:
                raise RuntimeError(f"{label} reached GD20 writer")
        try:
            attempt("ambiguous", ambiguous_writer=True)
        except TimeoutError:
            pass
        else:
            raise RuntimeError("ambiguous writer accepted")
        if (used[-1].writer_calls != 1 or
                not (base / "ambiguous/claim.json").is_file() or
                not (base / "ambiguous/evidence/stage-marker.json").is_file() or
                (base / "ambiguous/boundary.json").exists()):
            raise RuntimeError("ambiguous writer lost one-use evidence")
        before = len(used)
        try:
            attempt("success")
        except RuntimeError as exc:
            if "already exists" not in str(exc):
                raise RuntimeError("replay refused for another reason") from exc
        else:
            raise RuntimeError("replay accepted")
        if len(used) != before:
            raise RuntimeError("replay constructed a backend")
        try:
            entry.core.enter_once(config, port="GUEST-NO-PORT", arm_token="WRONG-TOKEN",
                                  output=base / "wrong-token", backend_factory=lambda *_: None,
                                  testing_guest=True)
        except RuntimeError as exc:
            if "exact reviewed stage arm token" not in str(exc):
                raise RuntimeError("wrong token refused for another reason") from exc
        else:
            raise RuntimeError("wrong token accepted")
        if (base / "wrong-token").exists():
            raise RuntimeError("wrong token created evidence")
    status_text = io.StringIO()
    with redirect_stdout(status_text), redirect_stderr(io.StringIO()):
        entry.main([])
    status = json.loads(status_text.getvalue())
    if not status.get("physical_entry_enabled") or not status.get("physical_writer_enabled"):
        raise RuntimeError("armed no-port status misreported")
    with (patch.object(recovery, "serial_python", forbidden_serial),
          patch.object(recovery, "ensure_client", forbidden_serial)):
        for args, expected in (
                (("--port", "UNUSED", "--arm-token", "WRONG-TOKEN"),
                 "exact reviewed stage arm token"),
                (("--port", "WRONG-PORT", "--arm-token", config.token),
                 "physical stage entry and writer remain disabled")):
            try:
                entry.main(list(args))
            except RuntimeError as exc:
                if expected not in str(exc):
                    raise RuntimeError("armed CLI refused for another reason") from exc
            else:
                raise RuntimeError("armed CLI reached a backend")
    if (entry.core.digest(offline.stage_output(19) / "boundary.json") != parent_before or
            original.verify_static() != original_before or
            (config.output.exists(), config.entry_lock.exists()) != fixed_before):
        raise RuntimeError("physical parent or fixed GD20 paths changed")
    summary = {"scope": "GD20 disposable guest entry; no COM4",
               "GD19_parent_sha256": parent_before,
               "GDNEXT_preflight": 84, "GDBK20_preflight": 42,
               "NATIVE": 42, "GDNEXT_postflight": 85,
               "backup_exports": 13,
               "persistent_delta": "exactly GD20 256-byte block",
               "signed_region_unchanged": True,
               "armed_no_port_wrong_token_wrong_port_stale_wrong_status_corrupt_target_replay_refused": True,
               "ambiguous_writer_claim_retained": True,
               "physical_writer_enabled": True,
               "batch_stopped_for_review": True,
               "guest_limits": ["identity and 13 exports use pinned guest fixture",
                                "RAM deletion is modeled by guest bridge",
                                "physical serial timing and disconnects are untested"],
               "evidence_dir": str(base / "success/evidence")}
    (base / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
