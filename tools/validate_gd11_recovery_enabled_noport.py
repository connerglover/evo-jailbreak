"""Check the armed GD11 CLI still refuses a wrong token without touching USB.

Run only after the narrowly reviewed physical enable diff is applied. This
never supplies the real arm token, transfers a program, or opens COM4.
"""

from __future__ import annotations

import json
import subprocess
import sys

from audit_launcher_registry import ROOT
import run_gd11_recovery_physical_candidate as controller
import run_gd11_recovery_usb_entry as entry


def main() -> dict:
    if not controller.PHYSICAL_WRITER_ENABLED or not entry.ENTRY_PHYSICAL_ENABLED:
        raise RuntimeError("enabled-mode check requires both reviewed flags")
    entry.verify_gate()
    protected = (controller.CLAIM, controller.CERTIFICATE,
                 controller.RECOVERY_OUTPUT)
    if any(path.exists() for path in protected):
        raise RuntimeError("physical GD11 recovery evidence was already claimed")
    command = [sys.executable, str(ROOT / "tools/run_gd11_recovery_usb_entry.py")]
    status = subprocess.run(command, capture_output=True, text=True, timeout=10)
    if status.returncode != 0:
        raise RuntimeError("default enabled CLI failed its read-only status")
    result = json.loads(status.stdout)
    if (result.get("physical_entry_enabled") is not True or
            result.get("physical_writer_enabled") is not True or
            result.get("evidence_directory_exists") is not False):
        raise RuntimeError("default enabled CLI did not remain read-only")
    wrong = subprocess.run(command + ["--port", "NO-PORT", "--arm-token", "WRONG"],
                           capture_output=True, text=True, timeout=10)
    if (wrong.returncode == 0 or
            "explicit reviewed GD11 recovery arm token" not in wrong.stderr):
        raise RuntimeError("wrong arm token was not rejected before USB")
    if any(path.exists() for path in protected):
        raise RuntimeError("no-port check created physical recovery evidence")
    return {"enabled_default_read_only": True,
            "wrong_token_noport_refused": True,
            "physical_evidence_unclaimed": True,
            "COM4_accessed": False}


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
