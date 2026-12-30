"""No-port tests for the disabled GD11 recovery USB entry protocol."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile

from audit_launcher_registry import ROOT
import run_gd11_recovery_usb_entry as entry
import run_gd11_recovery_physical_candidate as recovery


def main() -> None:
    if entry.ENTRY_PHYSICAL_ENABLED or recovery.PHYSICAL_WRITER_ENABLED:
        raise RuntimeError("physical GD11 recovery unexpectedly enabled")
    entry.verify_gate()
    if recovery.RECOVERY_OUTPUT.exists():
        raise RuntimeError("real recovery evidence directory already exists")
    cli = ROOT / "tools/run_gd11_recovery_usb_entry.py"
    default = subprocess.run([sys.executable, str(cli)], cwd=ROOT,
                             capture_output=True, text=True)
    if (default.returncode != 0 or
            json.loads(default.stdout).get("mode") != "read-only disabled entry" or
            recovery.RECOVERY_OUTPUT.exists()):
        raise RuntimeError("default CLI was not read-only")
    armed = subprocess.run([sys.executable, str(cli), "--port", "COM4",
                            "--arm-token", entry.ARM_TOKEN], cwd=ROOT,
                           capture_output=True, text=True)
    if (armed.returncode == 0 or "remain disabled" not in armed.stderr or
            recovery.RECOVERY_OUTPUT.exists()):
        raise RuntimeError("disabled armed CLI reached a physical backend")
    with tempfile.TemporaryDirectory(prefix="gd11-usb-entry-fake-",
                                     dir=ROOT / ".build") as temporary:
        base = Path(temporary)
        calls = []
        def factory(port: str, directory: Path):
            if port != "FAKE-NO-PORT" or not directory.is_dir():
                raise RuntimeError("fake backend constructed before evidence directory")
            calls.append("backend")
            return (port, directory)

        def runner(backend, directory: Path):
            if backend != ("FAKE-NO-PORT", directory) or not directory.is_dir():
                raise RuntimeError("fake runner did not receive prepared directory")
            calls.append("runner")
            return {"prepared": True}

        directory = base / "new-evidence"
        result = entry._enter_once(port="FAKE-NO-PORT", arm_token=entry.ARM_TOKEN,
                                   evidence_dir=directory, backend_factory=factory,
                                   runner=runner, testing=True)
        if result != {"prepared": True} or calls != ["backend", "runner"]:
            raise RuntimeError("fake full entry did not construct backend once")
        try:
            entry._enter_once(port="FAKE-NO-PORT", arm_token=entry.ARM_TOKEN,
                              evidence_dir=directory, backend_factory=factory,
                              runner=runner, testing=True)
        except RuntimeError as exc:
            if "already exists" not in str(exc) or calls != ["backend", "runner"]:
                raise
        else:
            raise RuntimeError("fake entry replay was accepted")
        partial = base / "partial-evidence"
        partial.mkdir()
        (partial / "events.jsonl").write_text("partial transfer\n")
        try:
            entry._enter_once(port="FAKE-NO-PORT", arm_token=entry.ARM_TOKEN,
                              evidence_dir=partial, backend_factory=factory,
                              runner=runner, testing=True)
        except RuntimeError as exc:
            if "already exists" not in str(exc) or calls != ["backend", "runner"]:
                raise
        else:
            raise RuntimeError("partial evidence directory was accepted")
        bad = base / "bad-token"
        try:
            entry._enter_once(port="FAKE-NO-PORT", arm_token="wrong",
                              evidence_dir=bad, backend_factory=factory,
                              runner=runner, testing=True)
        except RuntimeError as exc:
            if "arm token" not in str(exc) or bad.exists():
                raise
        else:
            raise RuntimeError("wrong arm token was accepted")
    if recovery.RECOVERY_OUTPUT.exists():
        raise RuntimeError("fake entry touched fixed physical recovery directory")
    print(json.dumps({"default_cli_read_only": True,
                      "armed_cli_refused_before_backend": True,
                      "fake_entry_created_evidence_directory_once": True,
                      "rerun_and_partial_directory_refused": True,
                      "wrong_arm_token_refused": True,
                      "physical_usb_used": False}, indent=2))


if __name__ == "__main__":
    main()
