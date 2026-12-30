"""One-use GD12 entry after GDR11 recovery; physical dispatch disabled.

The CLI has read-only status only. An in-process disposable guest can exercise
the same gate with a guest-only backend and fresh evidence directory.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Callable

from audit_launcher_registry import ROOT
import run_gd12_from_recovery_candidate as candidate


ENTRY_PHYSICAL_ENABLED = False
CONTROLLER = ROOT / "tools/run_gd12_from_recovery_candidate.py"
VALIDATOR = ROOT / "tools/validate_gd12_recovery_entry_guest.py"
CONTROLLER_SHA256 = "116962ea2936dee9b5018927c8db377bae072a554dc709efb7d5b1330c9c211d"
VALIDATOR_SHA256 = "c94398ae319e1330a359d9a1d936ff2a3d55e0465c45069de5db046061eb7983"
ARM_TOKEN = ("GD12-AFTER-GDR11-ONE-USE-" + CONTROLLER_SHA256[:16] + "-" +
             VALIDATOR_SHA256[:16])


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_gate() -> dict:
    if (digest(CONTROLLER) != CONTROLLER_SHA256 or
            digest(VALIDATOR) != VALIDATOR_SHA256):
        raise RuntimeError("reviewed GD12 controller or guest validator differs")
    parent = candidate.validate_parent()
    candidate.package_guard()
    if (candidate.CLAIM.exists() or candidate.BOUNDARY.exists() or
            candidate.EVIDENCE.exists()):
        raise RuntimeError("fixed GD12 claim, boundary, or evidence already exists")
    return parent


def _enter_once(*, port: str, arm_token: str, evidence_dir: Path,
                backend_factory: Callable, runner: Callable,
                testing: bool = False) -> dict:
    if not port or arm_token != ARM_TOKEN:
        raise RuntimeError("exact reviewed GD12 arm token and port required")
    if testing:
        if (port != "GUEST-NO-PORT" or
                backend_factory is candidate.PhysicalBackend or
                evidence_dir.resolve() == candidate.EVIDENCE.resolve() or
                not evidence_dir.resolve().is_relative_to((ROOT / ".build").resolve()) or
                evidence_dir.resolve().is_relative_to(candidate.original.BASE.resolve())):
            raise RuntimeError("test entry must use a disposable guest backend")
    elif (not ENTRY_PHYSICAL_ENABLED or not candidate.PHYSICAL_GD12_ENABLED):
        raise RuntimeError("GD12 physical entry and writer remain disabled")
    elif (port != "COM4" or evidence_dir != candidate.EVIDENCE or
          backend_factory is not candidate.PhysicalBackend):
        raise RuntimeError("GD12 physical port, path, or adapter differs")
    verify_gate()
    if evidence_dir.exists():
        raise RuntimeError("GD12 evidence directory already exists; never replay")
    evidence_dir.mkdir(parents=True, exist_ok=False)
    candidate.recovery.sync_directory(evidence_dir.parent)
    backend = backend_factory(port, evidence_dir)
    return runner(backend, evidence_dir)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port")
    parser.add_argument("--arm-token")
    args = parser.parse_args(argv)
    if args.port is None and args.arm_token is None:
        print(json.dumps({"physical_entry_enabled": ENTRY_PHYSICAL_ENABLED,
                          "physical_writer_enabled": candidate.PHYSICAL_GD12_ENABLED,
                          "controller_sha256": CONTROLLER_SHA256,
                          "validator_sha256": VALIDATOR_SHA256,
                          "fixed_GD12_claim_exists": candidate.CLAIM.exists(),
                          "fixed_GD12_evidence_exists": candidate.EVIDENCE.exists(),
                          "scope": "read-only status; no port opened"}, indent=2))
        return
    if not ENTRY_PHYSICAL_ENABLED or not candidate.PHYSICAL_GD12_ENABLED:
        parser.error("GD12 physical entry and writer remain disabled")
    if args.port is None or args.arm_token is None:
        parser.error("armed GD12 entry requires port and exact token")
    result = _enter_once(
        port=args.port, arm_token=args.arm_token,
        evidence_dir=candidate.EVIDENCE,
        backend_factory=candidate.PhysicalBackend,
        runner=lambda backend, directory: candidate.run_injected(
            backend, evidence=directory, entry_claimed_evidence=True))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
