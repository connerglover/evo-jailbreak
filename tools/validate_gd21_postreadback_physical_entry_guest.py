"""Exercise disabled physical GD21 readback entry with guest/no-port controls."""

from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path
import subprocess
import tempfile
from unittest.mock import patch

from audit_launcher_registry import ROOT
from validate_resident_v7_desktop_guest import PERSISTENT
from validate_v7_after_gd12_offline import GuestStageBackend
import run_gd11_recovery_physical_candidate as recovery
import run_v7_after_gd12_offline as offline
import run_gd21_postreadback_physical_entry as entry


SOURCE = ROOT / ".build/gd21-entry-guest-la1v7n8q/success/evidence/working.flash"


class GuestProbe(GuestStageBackend):
    def __init__(self, evidence: Path, package: dict, *, fault: str | None = None):
        super().__init__(evidence, 21, package, SOURCE)
        self.fault = fault

    def observe(self, name: str):
        if self.fault == "timeout":
            raise TimeoutError("simulated read-only transfer uncertainty")
        value = super().observe(name)
        if self.fault == "wrong_status" and name == "GDNEXT":
            return replace(value, value=85)
        if self.fault == "wrong_block" and name == "GDBK21":
            return replace(value, value=43)
        return value

    def backup_count(self) -> int:
        if self.fault == "backup_drift" and self.ram_python_names() == [] and self.counter > 0:
            return 12
        return super().backup_count()


def forbidden_serial(*_args, **_kwargs):
    raise RuntimeError("GD21 readback guest attempted physical serial")


def main() -> dict:
    if not entry.PHYSICAL_ENTRY_ENABLED or not entry.PHYSICAL_READBACK_ENABLED:
        raise RuntimeError("reviewed GD21 readback flags are not armed")
    entry.verify_arm_manifest()
    fixed_before = (entry.PHYSICAL_OUTPUT.exists(), entry.PHYSICAL_LOCK.exists())
    source = SOURCE.read_bytes()
    output = Path(tempfile.mkdtemp(prefix="gd21-readback-entry-guest-", dir=ROOT / ".build"))

    def attempt(label: str, fault: str | None = None):
        target = output / label
        lock = output / f"{label}-one-use-lock.json"
        used: list[GuestProbe] = []

        def factory(port: str, evidence: Path, package: dict):
            if port != "GUEST-NO-PORT":
                raise RuntimeError("guest readback factory received physical port")
            backend = GuestProbe(evidence, package, fault=fault)
            used.append(backend)
            return backend

        result = entry.enter_once(port="GUEST-NO-PORT", arm_token="GUEST-ONLY",
                                  output=target, lock=lock,
                                  backend_factory=factory, testing_guest=True)
        return result, target, lock, used

    with (patch.object(recovery, "serial_python", forbidden_serial),
          patch.object(recovery, "ensure_client", forbidden_serial)):
        result, success, lock, used = attempt("success")
        if (result["GDNEXT"] != 86 or result["GDBK21"] != 44 or
                result["archive_exports"] != 13 or
                not lock.is_file() or not (success / "claim.json").is_file() or
                not (success / "receipt.json").is_file() or
                used[0].flash.read_bytes()[PERSISTENT] != source[PERSISTENT] or
                used[0].ram_python_names()):
            raise RuntimeError("guest physical-adapter success lost evidence or flash")
        try:
            attempt("success")
        except RuntimeError as exc:
            if "already exists" not in str(exc):
                raise
        else:
            raise RuntimeError("successful readback entry replayed")
        for label, fault in (("timeout", "timeout"),
                             ("wrong-status", "wrong_status"),
                             ("wrong-block", "wrong_block"),
                             ("backup-drift", "backup_drift")):
            target, one_lock = output / label, output / f"{label}-one-use-lock.json"
            try:
                attempt(label, fault)
            except (RuntimeError, TimeoutError):
                pass
            else:
                raise RuntimeError(f"{label} reached a receipt")
            if (not one_lock.is_file() or not (target / "claim.json").is_file() or
                    (target / "receipt.json").exists()):
                raise RuntimeError(f"{label} failed to retain one-use claim")
            try:
                attempt(label)
            except RuntimeError as exc:
                if "already exists" not in str(exc):
                    raise
            else:
                raise RuntimeError(f"{label} replay reached USB backend")
        with (patch.object(entry, "PHYSICAL_ENTRY_ENABLED", True),
              patch.object(entry, "PHYSICAL_READBACK_ENABLED", True)):
            for port, token in (("WRONG", entry.ARM_TOKEN),
                                ("COM4", "WRONG-TOKEN")):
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
        refused = subprocess.run(("python", str(ROOT / "tools/run_gd21_postreadback_physical_entry.py"),
                                  "--port", port, "--arm-token", token),
                                 cwd=ROOT, capture_output=True, text=True)
        if refused.returncode == 0 or "exact reviewed COM4 port" not in refused.stderr:
            raise RuntimeError("armed CLI accepted a wrong port or token")
    status = subprocess.run(("python", str(ROOT / "tools/run_gd21_postreadback_physical_entry.py")),
                            cwd=ROOT, capture_output=True, text=True, check=True)
    if not json.loads(status.stdout)["physical_readback_enabled"]:
        raise RuntimeError("armed no-port status did not report enabled gate")
    if (entry.PHYSICAL_OUTPUT.exists(), entry.PHYSICAL_LOCK.exists()) != fixed_before:
        raise RuntimeError("guest test touched fixed physical paths")
    summary = {"physical_entry_enabled": True, "physical_readback_enabled": True,
               "physical_boundary_sha256": entry.BOUNDARY_SHA256,
               "arm_manifest_sha256": entry.offline.digest(entry.ARM_MANIFEST),
               "armed_adapter_sha256": entry.normalized_adapter_sha256(),
               "GDNEXT": 86, "GDBK21": 44, "archive_exports": 13,
               "guest_persistent_flash_unchanged": True,
               "timeout_wrong_status_wrong_block_backup_drift_claims_retained": True,
               "replay_refused": True,
               "wrong_port_token_refused_with_enabled_flags": True,
               "armed_CLI_wrong_port_token_refused": True,
               "armed_no_port_status_passed": True,
               "physical_fixed_paths_unchanged": True,
               "scope": "disposable guest and no-port controls; no COM4",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    main()
