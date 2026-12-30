"""Run GD12 entry and concrete adapter against disposable emulator flash.

Only USB/key/screen behavior is emulated. Device info, 13-export comparison,
and named RAM cleanup use the reviewed guest bridge rather than a calculator.
No serial port is opened, and physical GD12 flags remain false on disk.
"""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
import shutil
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from audit_launcher_registry import ROOT
from validate_resident_v7_desktop_guest import GuestDesktop, PERSISTENT, SIGNED
from validate_gd12_continuation_guest import SOURCE, SOURCE_SHA256_GD11
import run_gd11_recovery_candidate as original
import run_gd12_from_recovery_candidate as candidate
import run_gd12_recovery_usb_entry as entry
import run_resident_v7_usb as v7


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


class GuestPhysicalBackend(candidate.PhysicalBackend, GuestDesktop):
    """Use concrete GD12 adapter logic with guest USB I/O only."""

    def __init__(self, port: str, evidence_dir: Path, source: Path):
        if port != "GUEST-NO-PORT":
            raise RuntimeError("guest backend refuses physical port")
        GuestDesktop.__init__(self, evidence_dir, source)

    def call(self, *args: str) -> str:
        return GuestDesktop.call(self, *args)

    def info(self) -> str:
        return (original.BACKUP / "before-info.txt").read_text(encoding="utf-8")

    def screenshot(self, path: Path):
        return v7.DesktopUsb.screenshot(self, path)

    def writer(self, program: Path):
        if self.port != "GUEST-ONLY" or program.resolve() != candidate.artifacts.WRITER.resolve():
            raise RuntimeError("guest writer path or port differs")
        return self._capture12("GD12", candidate.native_result)


def forbidden_serial(*_args, **_kwargs):
    raise RuntimeError("GD12 guest attempted physical serial access")


def main() -> dict:
    if not entry.ENTRY_PHYSICAL_ENABLED or not candidate.PHYSICAL_GD12_ENABLED:
        raise RuntimeError("physical GD12 entry flags are not armed")
    if digest(SOURCE.read_bytes()) != SOURCE_SHA256_GD11:
        raise RuntimeError("post-GDR11 guest flash source differs")
    before_parent = (candidate.digest(candidate.recovery.CERTIFICATE),
                     candidate.digest(candidate.recovery.CLAIM),
                     original.verify_static())
    fixed = (candidate.CLAIM, candidate.BOUNDARY, candidate.EVIDENCE)
    before_fixed = [(p.exists(), candidate.digest(p) if p.is_file() else None)
                    for p in fixed]
    entry.verify_gate()
    metadata = v7.package()
    stage = metadata["by_index"][12]
    start = 16 + int(stage["target_vma"], 16)
    wanted = (v7.PACKAGE / "GCFIXD.data.bin").read_bytes()[12 * 256:13 * 256]
    source = SOURCE.read_bytes()
    if (source[start:start + 256] != b"\xff" * 256 or
            digest(wanted) != stage["content_sha256"]):
        raise RuntimeError("guest GD12 target is not the pinned erased block")
    output = Path(tempfile.mkdtemp(prefix="gd12-entry-guest-", dir=ROOT / ".build"))
    evidence = output / "evidence"
    claim = output / "claim.json"
    boundary = output / "boundary.json"
    source_copy = output / "source.flash"
    source_copy.write_bytes(source)
    used = []

    def factory(port: str, directory: Path):
        backend = GuestPhysicalBackend(port, directory, source_copy)
        used.append(backend)
        return backend

    def runner(backend: GuestPhysicalBackend, directory: Path):
        return candidate.run_injected(backend, claim=claim, boundary=boundary,
                                      evidence=directory, testing_guest=True,
                                      entry_claimed_evidence=True)

    with (patch.object(candidate.recovery, "serial_python", forbidden_serial),
          patch.object(candidate.recovery, "ensure_client", forbidden_serial)):
        result = entry._enter_once(port="GUEST-NO-PORT", arm_token=entry.ARM_TOKEN,
                                   evidence_dir=evidence, backend_factory=factory,
                                   runner=runner, testing=True)
        if len(used) != 1 or not isinstance(used[0], candidate.PhysicalBackend):
            raise RuntimeError("guest skipped concrete PhysicalBackend")
        backend = used[0]
        try:
            entry._enter_once(port="GUEST-NO-PORT", arm_token=entry.ARM_TOKEN,
                              evidence_dir=evidence, backend_factory=factory,
                              runner=runner, testing=True)
        except RuntimeError as exc:
            if "already exists" not in str(exc):
                raise RuntimeError("entry replay refused for wrong reason") from exc
        else:
            raise RuntimeError("GD12 guest entry replay was accepted")
    after = backend.flash.read_bytes()
    if (result.get("GDNEXT") != 77 or
            after[start:start + 256] != wanted or
            after[PERSISTENT.start:start] != source[PERSISTENT.start:start] or
            after[start + 256:PERSISTENT.stop] != source[start + 256:PERSISTENT.stop] or
            after[SIGNED] != source[SIGNED] or backend.ram_python_names() or
            not claim.is_file() or not boundary.is_file()):
        raise RuntimeError("guest GD12 flash delta, signed region, or boundary differs")
    if (before_parent != (candidate.digest(candidate.recovery.CERTIFICATE),
                          candidate.digest(candidate.recovery.CLAIM),
                          original.verify_static()) or
            before_fixed != [(p.exists(), candidate.digest(p) if p.is_file() else None)
                             for p in fixed]):
        raise RuntimeError("physical parent, original journal, or fixed GD12 paths changed")
    if not all(op in backend.operations for op in
               ("--list-files", "--keys", "--key", "--screenshot", "--delete-file")):
        raise RuntimeError("guest did not exercise USB/key/screen/cleanup path")
    try:
        entry.main(["--port", "COM4", "--arm-token", "WRONG-TOKEN"])
    except RuntimeError as exc:
        if "exact reviewed GD12 arm token" not in str(exc):
            raise RuntimeError("wrong-token CLI refused for another reason") from exc
    else:
        raise RuntimeError("enabled CLI accepted the wrong arm token")
    try:
        entry.main(["--port", "WRONG-PORT", "--arm-token", entry.ARM_TOKEN])
    except RuntimeError as exc:
        if "physical port, path, or adapter differs" not in str(exc):
            raise RuntimeError("wrong-port CLI refused for another reason") from exc
    else:
        raise RuntimeError("enabled CLI accepted an unreviewed port")
    status_output = io.StringIO()
    with redirect_stdout(status_output), redirect_stderr(io.StringIO()):
        entry.main([])
    status = json.loads(status_output.getvalue())
    if (status.get("physical_entry_enabled") is not True or
            status.get("physical_writer_enabled") is not True):
        raise RuntimeError("enabled no-port status misreported physical gate")
    summary = {"scope": "disposable guest through concrete GD12 adapter; no COM4",
               "entry": "one-use guest path; no-port status and wrong-token/port refused",
               "GDNEXT_before": 76, "GDBK12_before": 42,
               "NATIVE": 42, "GDNEXT_after": 77,
               "persistent_delta": "exactly GD12 256-byte block",
               "signed_region_unchanged": True,
               "parent_GD11_evidence_unchanged": True,
               "guest_limits": ["device info and 13-export backup use pinned guest fixture",
                                "RAM Python deletion is modeled by guest bridge",
                                "physical serial timing and disconnects are not exercised"],
               "evidence_dir": str(evidence)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                        encoding="utf-8")
    return summary


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
