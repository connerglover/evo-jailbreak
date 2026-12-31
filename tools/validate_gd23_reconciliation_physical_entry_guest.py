"""Disposable and refusal controls for disabled GD23 read-only USB adapter."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import tempfile
from unittest.mock import patch

from audit_launcher_registry import ROOT
from validate_resident_v7_desktop_guest import PERSISTENT
import reconcile_gd23_ambiguous_candidate as ambiguous
import run_gd11_recovery_physical_candidate as recovery
import run_gd23_reconciliation_physical_entry as entry


def forbidden_serial(*_args, **_kwargs):
    raise RuntimeError("GD23 reconciliation guest reached physical serial")


def main() -> dict:
    if not entry.PHYSICAL_ENTRY_ENABLED or not entry.PHYSICAL_READBACK_ENABLED:
        raise RuntimeError("reviewed GD23 reconciliation flags are not armed")
    entry.verify_arm_manifest()
    entry.verify_physical_cleanup_receipt()
    original_paths = (ambiguous.PHYSICAL_STAGE / "claim.json",
                      ambiguous.PHYSICAL_STAGE / "evidence/events.jsonl",
                      ambiguous.PHYSICAL_LOCK)
    original_hashes = tuple(entry.offline.digest(path) for path in original_paths)
    fixed_before = (entry.PHYSICAL_OUTPUT.exists(), entry.PHYSICAL_LOCK.exists(),
                    (ambiguous.PHYSICAL_STAGE / "boundary.json").exists())
    source = ambiguous.GUEST_SOURCE.read_bytes()
    output = Path(tempfile.mkdtemp(prefix="gd23-reconcile-entry-guest-", dir=ROOT / ".build"))

    def attempt(label: str, fault: str | None = None):
        target = output / label
        lock = output / f"{label}-one-use-lock.json"
        used = []

        def factory(evidence: Path, baseline: dict[str, bytes]):
            backend = entry.GuestReadbackBackend(evidence, baseline, fault=fault)
            used.append(backend)
            return backend

        result = entry.enter_once(port="GUEST-NO-PORT", arm_token="GUEST-ONLY",
                                  output=target, lock=lock,
                                  backend_factory=factory, testing_guest=True)
        return result, target, lock, used

    with (patch.object(recovery, "serial_python", forbidden_serial),
          patch.object(recovery, "ensure_client", forbidden_serial)):
        good, success, lock, used = attempt("success")
        if (good["GDNEXT"] != 88 or good["GDBK23"] != 44 or
                good["archive_exports"] != 13 or good["physical_run"] or
                good["original_GD23_boundary_created"] or
                not lock.is_file() or not (success / "claim.json").is_file() or
                not (success / "receipt.json").is_file() or
                used[0].inner.inner.flash.read_bytes()[PERSISTENT] != source[PERSISTENT] or
                used[0].ram_python_names()):
            raise RuntimeError("guest reconciliation receipt or flash differs")
        try:
            attempt("success")
        except RuntimeError as exc:
            if "already exists" not in str(exc):
                raise
        else:
            raise RuntimeError("successful reconciliation replayed")
        for label, fault in (("timeout", "transfer_timeout"),
                             ("wrong-status", "wrong_status"),
                             ("wrong-block", "wrong_block"),
                             ("backup-drift", "post_export_drift")):
            target, one_lock = output / label, output / f"{label}-one-use-lock.json"
            try:
                attempt(label, fault)
            except (RuntimeError, TimeoutError):
                pass
            else:
                raise RuntimeError(f"{label} reached receipt")
            if (not one_lock.is_file() or not (target / "claim.json").is_file() or
                    (target / "receipt.json").exists()):
                raise RuntimeError(f"{label} lost one-use claim")
            try:
                attempt(label)
            except RuntimeError as exc:
                if "already exists" not in str(exc):
                    raise
            else:
                raise RuntimeError(f"{label} replay reached backend")
        with (patch.object(entry, "PHYSICAL_ENTRY_ENABLED", True),
              patch.object(entry, "PHYSICAL_READBACK_ENABLED", True)):
            for port, token in (("WRONG", entry.ARM_TOKEN), ("COM4", "WRONG-TOKEN")):
                try:
                    entry.enter_once(port=port, arm_token=token,
                                     output=entry.PHYSICAL_OUTPUT,
                                     lock=entry.PHYSICAL_LOCK,
                                     backend_factory=entry.PhysicalReadbackBackend)
                except RuntimeError as exc:
                    if "disabled" not in str(exc):
                        raise
                else:
                    raise RuntimeError("wrong port/token reached physical backend")
    for port, token in (("WRONG-PORT", entry.ARM_TOKEN),
                        ("COM4", "WRONG-TOKEN")):
        refused = subprocess.run(("python", str(ROOT / "tools/run_gd23_reconciliation_physical_entry.py"),
                                  "--port", port, "--arm-token", token),
                                 cwd=ROOT, capture_output=True, text=True)
        if refused.returncode == 0 or "exact reviewed COM4 port" not in refused.stderr:
            raise RuntimeError("armed CLI accepted wrong port or token")
    status = subprocess.run(("python", str(ROOT / "tools/run_gd23_reconciliation_physical_entry.py")),
                            cwd=ROOT, capture_output=True, text=True, check=True)
    if not json.loads(status.stdout)["physical_readback_enabled"]:
        raise RuntimeError("armed no-port status did not report enabled gate")
    if ((entry.PHYSICAL_OUTPUT.exists(), entry.PHYSICAL_LOCK.exists(),
         (ambiguous.PHYSICAL_STAGE / "boundary.json").exists()) != fixed_before or
            tuple(entry.offline.digest(path) for path in original_paths) != original_hashes):
        raise RuntimeError("guest controls changed original or fixed physical evidence")
    summary = {"physical_entry_enabled": True, "physical_readback_enabled": True,
               "saved_physical_state": "AWAITING_READBACK",
               "arm_manifest_sha256": entry.offline.digest(entry.ARM_MANIFEST),
               "armed_adapter_sha256": entry.normalized_adapter_sha256(),
               "cleanup_boundary_sha256": entry.CLEANUP_BOUNDARY_SHA256,
               "guest_GDNEXT": 88, "guest_GDBK23": 44, "guest_exports": 13,
               "guest_persistent_flash_unchanged": True,
               "timeout_wrong_status_wrong_block_backup_drift_claims_retained": True,
               "replay_refused": True, "wrong_port_token_refused": True,
               "armed_wrong_port_token_CLI_refused": True,
               "armed_no_port_status_passed": True,
               "original_claim_events_lock_unchanged": True,
               "physical_fixed_paths_unchanged": True,
               "scope": "disabled physical adapter tested only against disposable guest",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    main()
