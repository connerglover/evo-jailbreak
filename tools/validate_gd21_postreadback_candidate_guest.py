"""Guest-only one-use GD21 readback and refusal controls; never uses COM4."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import tempfile
from unittest.mock import patch

from audit_launcher_registry import ROOT
from validate_resident_v7_desktop_guest import PERSISTENT
from run_gd21_postreadback_candidate import (GUEST_SOURCE_SHA, PHYSICAL_EXECUTION_ENABLED,
                                             PHYSICAL_LOCK, PHYSICAL_OUTPUT,
                                             run_guest_once)
from plan_v7_gd19_dual_dispatch import sha
import run_gd11_recovery_physical_candidate as recovery


SOURCE = ROOT / ".build/gd21-entry-guest-la1v7n8q/success/evidence/working.flash"


def forbidden_serial(*_args, **_kwargs):
    raise RuntimeError("guest readback attempted physical serial access")


def main() -> dict:
    if PHYSICAL_EXECUTION_ENABLED or sha(SOURCE.read_bytes()) != GUEST_SOURCE_SHA:
        raise RuntimeError("guest readback source or physical gate changed")
    fixed_before = (PHYSICAL_OUTPUT.exists(), PHYSICAL_LOCK.exists())
    output = Path(tempfile.mkdtemp(prefix="gd21-postreadback-guest-", dir=ROOT / ".build"))
    with (patch.object(recovery, "serial_python", forbidden_serial),
          patch.object(recovery, "ensure_client", forbidden_serial)):
        good = output / "success"
        receipt = run_guest_once(SOURCE, good)
        lock = output / "success-one-use-lock.json"
        if (receipt["GDNEXT"] != 86 or receipt["GDBK21"] != 44 or
                not lock.is_file() or not (good / "claim.json").is_file() or
                not (good / "receipt.json").is_file() or
                (good / "evidence/working.flash").read_bytes()[PERSISTENT] !=
                SOURCE.read_bytes()[PERSISTENT]):
            raise RuntimeError("guest receipt, durable lock, or persistent image differs")
        try:
            run_guest_once(SOURCE, good)
        except RuntimeError as exc:
            if "already exists" not in str(exc):
                raise
        else:
            raise RuntimeError("one-use guest readback replay reached transport")
        for label, fault in (("timeout", "transfer_timeout"),
                             ("wrong-status", "wrong_status"),
                             ("wrong-block", "wrong_block"),
                             ("export-drift", "post_export_drift")):
            target = output / label
            try:
                run_guest_once(SOURCE, target, fault=fault)
            except (RuntimeError, TimeoutError):
                pass
            else:
                raise RuntimeError(f"{label} reached completed receipt")
            if (not (output / f"{label}-one-use-lock.json").is_file() or
                    not (target / "claim.json").is_file() or
                    (target / "receipt.json").exists()):
                raise RuntimeError(f"{label} lost claim or wrote receipt")
            try:
                run_guest_once(SOURCE, target)
            except RuntimeError as exc:
                if "already exists" not in str(exc):
                    raise
            else:
                raise RuntimeError(f"{label} replay reached probe")
    no_port = subprocess.run(("python", str(ROOT / "tools/run_gd21_postreadback_candidate.py"),
                              "--port", "COM4"), cwd=ROOT, capture_output=True, text=True)
    if no_port.returncode == 0 or "unrecognized arguments" not in no_port.stderr:
        raise RuntimeError("physical port argument was accepted")
    if (PHYSICAL_OUTPUT.exists(), PHYSICAL_LOCK.exists()) != fixed_before:
        raise RuntimeError("guest controls changed fixed physical output or lock")
    result = {"physical_execution_enabled": False,
              "GDNEXT": 86, "GDBK21": 44,
              "physical_GD21_boundary_sha256": receipt["physical_boundary_sha256"],
              "guest_persistent_flash_unchanged": True,
              "one_use_lock_and_claim_before_probe": True,
              "success_replay_refused": True,
              "timeout_wrong_status_wrong_block_export_drift_claims_retained": True,
              "ambiguous_replay_refused": True,
              "COM4_argument_refused": True,
              "physical_fixed_paths_unchanged": True,
              "scope": "disposable guest probe; identity/exports modeled from saved physical evidence",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    main()
