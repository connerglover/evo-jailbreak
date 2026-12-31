"""Exercise the disabled GD14 physical entry with disposable guest/fake paths."""

from __future__ import annotations

from dataclasses import replace
import hashlib
import io
import json
from pathlib import Path
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from audit_launcher_registry import ROOT
from validate_resident_v7_desktop_guest import PERSISTENT, SIGNED
from validate_v7_after_gd12_offline import GuestStageBackend
from validate_v7_gd14_after_gd13_offline import SOURCE, SOURCE_SHA256
import run_gd11_recovery_candidate as original
import run_gd11_recovery_physical_candidate as recovery
import run_gd14_physical_entry as entry
import run_v7_after_gd12_offline as offline
import run_resident_v7_usb as v7


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


class GuestEntryBackend(GuestStageBackend):
    def __init__(self, evidence: Path, index: int, package: dict, source: Path,
                 *, stale: bool = False, wrong_status: bool = False,
                 ambiguous_writer: bool = False):
        super().__init__(evidence, index, package, source)
        self.stale = stale
        self.wrong_status = wrong_status
        self.ambiguous_writer = ambiguous_writer
        self.writer_calls = 0

    def observe(self, name: str):
        observed = super().observe(name)
        if self.stale and name == "GDBK14":
            return replace(observed, captured_at=observed.captured_at - 301)
        if self.wrong_status and name == "GDNEXT":
            return replace(observed, value=77)
        return observed

    def writer(self):
        self.writer_calls += 1
        if self.ambiguous_writer:
            raise TimeoutError("ambiguous guest GD14 writer")
        return super().writer()


def forbidden_serial(*_args, **_kwargs):
    raise RuntimeError("GD14 guest attempted physical serial access")


def main() -> dict:
    if not entry.ENTRY_PHYSICAL_ENABLED or not entry.PHYSICAL_WRITER_ENABLED:
        raise RuntimeError("reviewed GD14 physical flags are not armed")
    source = SOURCE.read_bytes()
    if digest(source) != SOURCE_SHA256:
        raise RuntimeError("post-GD13 guest source changed")
    parent_before = entry.digest((entry.offline.stage_output(13) / "boundary.json"))
    original_before = original.verify_static()
    fixed_before = (entry.OUTPUT.exists(), entry.ENTRY_LOCK.exists())
    entry.verify_gate()
    package = offline.artifacts(14)
    stage = v7.package()["by_index"][14]
    target = 16 + int(stage["target_vma"], 16)
    wanted = (v7.PACKAGE / "GCFIXD.data.bin").read_bytes()[14 * 256:15 * 256]
    if source[target:target + 256] != b"\xff" * 256 or digest(wanted) != stage["content_sha256"]:
        raise RuntimeError("GD14 guest target is not erased")
    output = Path(tempfile.mkdtemp(prefix="gd14-entry-guest-", dir=ROOT / ".build"))
    source_copy = output / "source.flash"
    source_copy.write_bytes(source)
    used: list[GuestEntryBackend] = []

    def attempt(label: str, **options):
        location = output / label
        def factory(port: str, evidence: Path):
            if port != "GUEST-NO-PORT":
                raise RuntimeError("guest factory refused physical port")
            backend = GuestEntryBackend(evidence, 14, package, source_copy, **options)
            used.append(backend)
            return backend
        return entry.enter_once(port="GUEST-NO-PORT", arm_token=entry.ARM_TOKEN,
                                output=location, backend_factory=factory, testing_guest=True)

    with (patch.object(recovery, "serial_python", forbidden_serial),
          patch.object(recovery, "ensure_client", forbidden_serial)):
        success = attempt("success")
        backend = used[-1]
        after = backend.flash.read_bytes()
        if (success.get("GDNEXT") != 79 or backend.writer_calls != 1 or
                after[target:target + 256] != wanted or
                after[PERSISTENT.start:target] != source[PERSISTENT.start:target] or
                after[target + 256:PERSISTENT.stop] != source[target + 256:PERSISTENT.stop] or
                after[SIGNED] != source[SIGNED] or backend.ram_python_names() or
                not (output / "success/claim.json").is_file() or
                not (output / "success/boundary.json").is_file() or
                not all(op in backend.operations for op in
                        ("--list-files", "--keys", "--key", "--screenshot", "--delete-file"))):
            raise RuntimeError("GD14 guest entry did not write exactly its target block")
        for label, options in (("stale", {"stale": True}),
                               ("wrong-status", {"wrong_status": True})):
            prior = len(used)
            try:
                attempt(label, **options)
            except RuntimeError:
                pass
            else:
                raise RuntimeError(f"{label} GD14 entry reached completion")
            if len(used) != prior + 1 or used[-1].writer_calls:
                raise RuntimeError(f"{label} reached GD14 writer")
        try:
            attempt("ambiguous", ambiguous_writer=True)
        except TimeoutError:
            pass
        else:
            raise RuntimeError("ambiguous GD14 writer was accepted")
        if (used[-1].writer_calls != 1 or
                not (output / "ambiguous/claim.json").is_file() or
                not (output / "ambiguous/evidence/stage-marker.json").is_file() or
                (output / "ambiguous/boundary.json").exists()):
            raise RuntimeError("ambiguous GD14 writer lost its one-use claim")
        prior = len(used)
        try:
            attempt("success")
        except RuntimeError as exc:
            if "already exists" not in str(exc):
                raise RuntimeError("GD14 replay refused for the wrong reason") from exc
        else:
            raise RuntimeError("GD14 replay was accepted")
        if len(used) != prior:
            raise RuntimeError("GD14 replay constructed a backend")
        try:
            entry.enter_once(port="GUEST-NO-PORT", arm_token="WRONG-TOKEN",
                             output=output / "wrong-token",
                             backend_factory=lambda *_: forbidden_serial(), testing_guest=True)
        except RuntimeError as exc:
            if "exact reviewed GD14 arm token" not in str(exc):
                raise RuntimeError("wrong token refused for another reason") from exc
        else:
            raise RuntimeError("wrong token was accepted")
        if (output / "wrong-token").exists():
            raise RuntimeError("wrong token created evidence")
    status_output = io.StringIO()
    with redirect_stdout(status_output), redirect_stderr(io.StringIO()):
        entry.main([])
    status = json.loads(status_output.getvalue())
    if (status.get("physical_entry_enabled") is not True or
            status.get("physical_writer_enabled") is not True):
        raise RuntimeError("GD14 no-port status misreported the armed gate")
    with (patch.object(recovery, "serial_python", forbidden_serial),
          patch.object(recovery, "ensure_client", forbidden_serial)):
        try:
            entry.main(["--port", "UNUSED", "--arm-token", "WRONG-TOKEN"])
        except RuntimeError as exc:
            if "exact reviewed GD14 arm token" not in str(exc):
                raise RuntimeError("wrong-token CLI refused for another reason") from exc
        else:
            raise RuntimeError("wrong-token CLI reached physical backend")
        try:
            entry.main(["--port", "WRONG-PORT", "--arm-token", entry.ARM_TOKEN])
        except RuntimeError as exc:
            if "GD14 physical entry and writer remain disabled" not in str(exc):
                raise RuntimeError("wrong-port CLI refused for another reason") from exc
        else:
            raise RuntimeError("wrong-port CLI reached physical backend")
    if (entry.digest((entry.offline.stage_output(13) / "boundary.json")) != parent_before or
            original.verify_static() != original_before or
            (entry.OUTPUT.exists(), entry.ENTRY_LOCK.exists()) != fixed_before):
        raise RuntimeError("physical GD13, GD11, or fixed GD14 evidence changed")
    summary = {"scope": "GD14 disposable guest entry; no COM4",
               "GD13_parent_sha256": parent_before,
               "GDNEXT_preflight": 78, "GDBK14_preflight": 42,
               "NATIVE": 42, "GDNEXT_postflight": 79,
               "backup_exports": 13, "persistent_delta": "exactly GD14 256-byte block",
               "signed_region_unchanged": True,
               "armed_no_port_wrong_token_port_stale_wrong_status_replay_refused": True,
               "ambiguous_writer_claim_retained": True,
               "physical_writer_enabled": True,
               "guest_limits": ["identity and 13 exports use pinned guest fixture",
                                "RAM deletion is modeled by guest bridge",
                                "physical serial timing and disconnects are untested"],
               "evidence_dir": str(output / "success/evidence")}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
