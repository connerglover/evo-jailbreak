"""Saved GD23 ambiguity and disposable read-only reconciliation controls."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import tempfile
from unittest.mock import patch

from audit_launcher_registry import ROOT
from validate_resident_v7_desktop_guest import PERSISTENT
import reconcile_gd23_ambiguous_candidate as candidate
import run_gd11_recovery_physical_candidate as recovery
import run_gd23_postreadback_candidate as guest


def forbidden_serial(*_args, **_kwargs):
    raise RuntimeError("GD23 reconciliation guest attempted physical serial access")


def main() -> dict:
    if candidate.PHYSICAL_RECONCILIATION_ENABLED or guest.PHYSICAL_EXECUTION_ENABLED:
        raise RuntimeError("GD23 physical reconciliation is enabled")
    fixed_before = (candidate.PHYSICAL_STAGE / "boundary.json").exists(), \
        guest.PHYSICAL_OUTPUT.exists(), guest.PHYSICAL_LOCK.exists()
    state = candidate.inspect_saved_ambiguity()
    if (state["state"] != "AWAITING_READBACK" or
            state["postflight_result"] != "MISSING" or
            state["user_exports_before_writer"] != 13):
        raise RuntimeError("saved GD23 ambiguity was treated as complete")
    output = Path(tempfile.mkdtemp(prefix="gd23-ambiguity-guest-", dir=ROOT / ".build"))
    source = candidate.GUEST_SOURCE.read_bytes()
    with (patch.object(recovery, "serial_python", forbidden_serial),
          patch.object(recovery, "ensure_client", forbidden_serial)):
        positive = output / "positive"
        result = candidate.run_guest_readback(positive)
        receipt = result["guest_readback"]
        if (result["physical_result"] != "UNRESOLVED" or
                result["saved_physical_state"] != "AWAITING_READBACK" or
                receipt["GDNEXT"] != 88 or receipt["GDBK23"] != 44 or
                not (positive / "claim.json").is_file() or
                not (positive / "receipt.json").is_file() or
                (positive / "evidence/working.flash").read_bytes()[PERSISTENT] !=
                source[PERSISTENT]):
            raise RuntimeError("guest readback or physical unresolved state differs")
        try:
            candidate.run_guest_readback(positive)
        except RuntimeError as exc:
            if "already exists" not in str(exc):
                raise
        else:
            raise RuntimeError("positive guest readback replayed")
        for label, fault in (("timeout", "transfer_timeout"),
                             ("wrong-status", "wrong_status"),
                             ("wrong-block", "wrong_block"),
                             ("export-drift", "post_export_drift")):
            target = output / label
            try:
                candidate.run_guest_readback(target, fault=fault)
            except (RuntimeError, TimeoutError):
                pass
            else:
                raise RuntimeError(f"{label} reached completed receipt")
            if (not (output / f"{label}-one-use-lock.json").is_file() or
                    not (target / "claim.json").is_file() or
                    (target / "receipt.json").exists()):
                raise RuntimeError(f"{label} lost one-use claim")
            try:
                candidate.run_guest_readback(target)
            except RuntimeError as exc:
                if "already exists" not in str(exc):
                    raise
            else:
                raise RuntimeError(f"{label} replayed")
        for field in ("CLAIM_SHA", "MARKER_SHA", "EVENTS_SHA", "LOCK_SHA"):
            with patch.object(candidate, field, "0" * 64):
                try:
                    candidate.inspect_saved_ambiguity()
                except RuntimeError as exc:
                    if "missing or differs" not in str(exc):
                        raise
                else:
                    raise RuntimeError(f"changed {field} pin was accepted")
    refused = subprocess.run(("python", str(ROOT / "tools/reconcile_gd23_ambiguous_candidate.py"),
                              "--port", "COM4"), cwd=ROOT, capture_output=True, text=True)
    if refused.returncode == 0 or "unrecognized arguments" not in refused.stderr:
        raise RuntimeError("physical reconciliation port argument was accepted")
    fixed_after = (candidate.PHYSICAL_STAGE / "boundary.json").exists(), \
        guest.PHYSICAL_OUTPUT.exists(), guest.PHYSICAL_LOCK.exists()
    if fixed_after != fixed_before:
        raise RuntimeError("guest controls changed physical GD23 paths")
    summary = {"saved_physical_state": "AWAITING_READBACK",
               "physical_result": "UNRESOLVED",
               "guest_GDNEXT": 88, "guest_GDBK23": 44,
               "guest_persistent_flash_unchanged": True,
               "timeout_wrong_status_wrong_block_export_drift_claims_retained": True,
               "ambiguous_replay_refused": True,
               "saved_claim_marker_events_lock_pin_refusals": True,
               "COM4_argument_refused": True,
               "physical_boundary_output_lock_unchanged": True,
               "scope": "saved physical evidence inspection and disposable guest; no USB",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    main()
