"""Disabled, explicit GD11 recovery USB entry protocol.

Default CLI is read-only. The armed path is unreachable until an independent
review changes the physical gate and repins the exact controller/test files.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Callable

from audit_launcher_registry import ROOT
import run_gd11_recovery_physical_candidate as recovery


ENTRY_PHYSICAL_ENABLED = False
CONTROLLER = ROOT / "tools/run_gd11_recovery_physical_candidate.py"
VALIDATOR = ROOT / "tools/validate_gd11_recovery_physical_candidate.py"
CONTROLLER_SHA256 = "171f0c08b5b0a0fbdcf7123deec63e4d8c907fafca75170daa709c93c23c3a87"
VALIDATOR_SHA256 = "41055156e45fe2af03ba233bcef8d15689a1a749ec4922f2bc61a1b5c98a459b"
ARM_TOKEN = ("GD11-GDR11-v2-ONE-USE-" + CONTROLLER_SHA256[:16] + "-" +
             VALIDATOR_SHA256[:16])


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_gate() -> None:
    if (digest(CONTROLLER) != CONTROLLER_SHA256 or
            digest(VALIDATOR) != VALIDATOR_SHA256):
        raise RuntimeError("reviewed GD11 controller or validator file differs")
    recovery.offline.verify_static()
    if recovery.CLAIM.exists() or recovery.CERTIFICATE.exists() or \
            (recovery.RECOVERY_OUTPUT / recovery.EVIDENCE_MARKER_NAME).exists():
        raise RuntimeError("GD11 recovery one-use claim or boundary already exists")


def _enter_once(*, port: str, arm_token: str, evidence_dir: Path,
                backend_factory: Callable, runner: Callable,
                testing: bool = False) -> dict:
    """Shared protocol; tests inject a fake backend/runner and disposable dir."""
    if arm_token != ARM_TOKEN or not port:
        raise RuntimeError("explicit reviewed GD11 recovery arm token and port required")
    if testing and (port != "FAKE-NO-PORT" or
                    backend_factory is recovery.PhysicalBackend or
                    runner is recovery.run_fake_or_reviewed_backend or
                    evidence_dir.resolve() == recovery.RECOVERY_OUTPUT.resolve()):
        raise RuntimeError("test entry must use a disposable fake backend")
    if not testing and (not ENTRY_PHYSICAL_ENABLED or not recovery.PHYSICAL_WRITER_ENABLED):
        raise RuntimeError("GD11 recovery USB entry and writer remain disabled")
    verify_gate()
    if not testing and evidence_dir.resolve() != recovery.RECOVERY_OUTPUT.resolve():
        raise RuntimeError("GD11 recovery evidence directory differs")
    if evidence_dir.exists():
        raise RuntimeError("GD11 recovery evidence directory already exists; do not replay")
    evidence_dir.mkdir(parents=True, exist_ok=False)
    recovery.sync_directory(evidence_dir.parent)
    backend = backend_factory(port, evidence_dir)
    return runner(backend, evidence_dir)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port")
    parser.add_argument("--arm-token")
    args = parser.parse_args()
    if args.port is None and args.arm_token is None:
        print(json.dumps({"mode": "read-only disabled entry",
                          "physical_entry_enabled": ENTRY_PHYSICAL_ENABLED,
                          "physical_writer_enabled": recovery.PHYSICAL_WRITER_ENABLED,
                          "controller_sha256": CONTROLLER_SHA256,
                          "validator_sha256": VALIDATOR_SHA256,
                          "evidence_directory_exists": recovery.RECOVERY_OUTPUT.exists()},
                         indent=2))
        return
    if not ENTRY_PHYSICAL_ENABLED or not recovery.PHYSICAL_WRITER_ENABLED:
        parser.error("GD11 recovery physical entry and writer remain disabled")
    if args.port is None or args.arm_token is None:
        parser.error("armed GD11 recovery requires both port and exact token")
    result = _enter_once(port=args.port, arm_token=args.arm_token,
                         evidence_dir=recovery.RECOVERY_OUTPUT,
                         backend_factory=recovery.PhysicalBackend,
                         runner=lambda backend, directory:
                             recovery.run_fake_or_reviewed_backend(
                                 backend, evidence_dir=directory))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
