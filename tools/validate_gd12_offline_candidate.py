"""Disposable fake-backend controls for the GD12 continuation model."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT
from run_gd11_recovery_candidate import verify_static
from run_gd12_offline_candidate import FakeBackend, INTENT_NAME, run_offline
from validate_gd12_recovery_guest_parent import latest_guest
from validate_gd12_recovery_parent import PREFLIGHT_BLOCK_SCREEN, sha


def main() -> dict:
    guest = latest_guest()
    certificate = guest / "certificate.json"
    claim = guest / "claim.json"
    evidence = guest / "evidence"
    parent_before = (sha(certificate), sha(claim), verify_static())
    status_screen = Path(json.loads(certificate.read_text(encoding="utf-8"))
                         ["postflight"]["screen"])
    backup = {f"Archive{i:02d}": hashlib.sha256(f"fake-{i}".encode()).hexdigest()
              for i in range(13)}
    with tempfile.TemporaryDirectory(prefix="gd12-offline-model-", dir=ROOT / ".build") as name:
        folder = Path(name)

        def backend(label: str, **kwargs) -> FakeBackend:
            screens = folder / f"{label}-screens"
            screens.mkdir()
            return FakeBackend(screens, "d36949b2d1cc503bf7a8eaaccd600ae26402c6b793cf28fef50f101e0e5e7d4c",
                               status_screen, PREFLIGHT_BLOCK_SCREEN, backup, **kwargs)

        def execute(label: str, test_backend: FakeBackend, *, cert=certificate) -> dict:
            return run_offline(test_backend, folder / label,
                               parent_certificate=cert, parent_claim=claim,
                               parent_evidence=evidence)

        good = backend("good")
        result = execute("good", good)
        if (good.writes != 1 or good.backups != 2 or
                result.get("GDNEXT_preflight") != 76 or
                result.get("GDBK12_preflight") != 42 or
                not (folder / "good" / INTENT_NAME).is_file()):
            raise RuntimeError("GD12 fake positive did not reach guarded writer")

        def rejected(label: str, **kwargs) -> None:
            trial = backend(label, **kwargs)
            try:
                execute(label, trial)
            except RuntimeError:
                pass
            else:
                raise RuntimeError(f"{label} reached a fake GD12 writer")
            if trial.writes:
                raise RuntimeError(f"{label} wrote before guard refusal")

        rejected("wrong-block", wrong_block=True)
        rejected("wrong-status", wrong_status=True)
        rejected("stale-probe", stale_probe=True)
        changed_backup = dict(backup)
        changed_backup["Archive00"] = "0" * 64
        rejected("backup-changed", second_backup=changed_backup)
        trial = backend("wrong-identity")
        trial.identity = "0" * 64
        try:
            execute("wrong-identity", trial)
        except RuntimeError:
            pass
        else:
            raise RuntimeError("wrong identity reached GD12 writer")
        if trial.writes:
            raise RuntimeError("wrong identity wrote")

        modified = json.loads(certificate.read_text(encoding="utf-8"))
        modified["package_sha256"] = "0" * 64
        forged_cert = folder / "forged-parent.json"
        forged_cert.write_text(json.dumps(modified), encoding="utf-8")
        trial = backend("forged-parent")
        try:
            execute("forged-parent", trial, cert=forged_cert)
        except RuntimeError:
            pass
        else:
            raise RuntimeError("forged parent reached GD12 writer")
        if trial.writes:
            raise RuntimeError("forged parent wrote")

        replay = backend("replay")
        try:
            execute("good", replay)
        except RuntimeError:
            pass
        else:
            raise RuntimeError("GD12 output replay was accepted")
        if replay.writes:
            raise RuntimeError("GD12 replay wrote")
    if parent_before != (sha(certificate), sha(claim), verify_static()):
        raise RuntimeError("GD11 parent or original ambiguous evidence changed")
    return {"scope": "offline fake backend; no COM4 or flash write",
            "parent": str(guest), "GDNEXT76_GDBK12_42_backup13": True,
            "model_writer_calls": 1,
            "wrong_status_block_identity_backup_stale_parent_replay_refused": True,
            "actual_GD12_postflight": "not tested"}


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
