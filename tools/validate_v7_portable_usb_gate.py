"""Fake and no-port controls for the disabled portable v7 package gate."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

from audit_launcher_registry import ROOT
from preflight_resident_v6_usb import BASELINE_INDEX, baseline, identity, parse_info
from run_v7_portable_usb import EXPECTED_GCRES, package, verify_snapshot
from usb_client import load_client


ZIP = ROOT / ".build/v7-portable-check-f7kzikus/first/evo-sdk-release-v7-portable.zip"
INFO = """  bsp-version: 7.1.0
  id: 123456789
  pkg-version: 7.1.0.4421
  product: 23-42
  total-flash: 16777216
  total-ram: 1048576
"""


def refusal(fn, contains: str) -> None:
    try:
        fn()
    except RuntimeError as exc:
        if contains not in str(exc):
            raise RuntimeError("portable gate refused for an unexpected reason") from exc
    else:
        raise RuntimeError("portable gate accepted a changed input")


def main() -> None:
    output = Path(tempfile.mkdtemp(prefix="v7-portable-gate-", dir=ROOT / ".build"))
    verified = package(ZIP)
    saved = baseline(BASELINE_INDEX, load_client())
    exports = {name: (BASELINE_INDEX.parent / item["filename"]).read_bytes()
               for name, item in saved.items()}
    fake_identity = hashlib.sha256(json.dumps(identity(parse_info(INFO)),
                                              sort_keys=True).encode()).hexdigest()
    snapshot = verify_snapshot(INFO, EXPECTED_GCRES, exports,
                               expected_identity=fake_identity)
    refusal(lambda: verify_snapshot(INFO.replace("123456789", "123456788"),
                                    EXPECTED_GCRES, exports,
                                    expected_identity=fake_identity), "identity")
    changed_layout = (EXPECTED_GCRES[0], "GCSPACE 16517352 0", EXPECTED_GCRES[2])
    refusal(lambda: verify_snapshot(INFO, changed_layout, exports,
                                    expected_identity=fake_identity), "layout")
    changed_exports = dict(exports)
    first = next(iter(changed_exports))
    changed_exports[first] = changed_exports[first][:-1] + bytes((changed_exports[first][-1] ^ 1,))
    refusal(lambda: verify_snapshot(INFO, EXPECTED_GCRES, changed_exports,
                                    expected_identity=fake_identity), "backup")
    changed_zip = output / "changed.zip"
    with zipfile.ZipFile(ZIP) as original, zipfile.ZipFile(
            changed_zip, "w", compression=zipfile.ZIP_DEFLATED) as changed:
        for name in original.namelist():
            data = original.read(name)
            if name.endswith("stage-00-data.py"):
                data = data[:-1] + bytes((data[-1] ^ 1,))
            changed.writestr(name, data)
    refusal(lambda: package(changed_zip), "artifact differs")
    cli = ROOT / "tools/run_v7_portable_usb.py"
    for args in (("--port", "COM_FAKE", "--install"), ("--probe",)):
        result = subprocess.run([sys.executable, str(cli), "--zip", str(ZIP), *args],
                                capture_output=True, text=True)
        if result.returncode != 2 or "physical USB modes are disabled" not in result.stderr:
            raise RuntimeError("disabled portable USB mode did not refuse before port access")
    summary = {"zip_sha256": verified["zip_sha256"],
               "payload_files": verified["payload_files"],
               "stage_count": verified["stages"],
               "wrapper_count": verified["wrappers"],
               "fake_snapshot_archive_exports": snapshot["matched_archive_variables"],
               "wrong_identity_refused": True,
               "wrong_layout_refused": True,
               "changed_export_refused": True,
               "changed_zip_refused": True,
               "physical_modes_refused_before_port": True,
               "scope": "offline/fake only; no COM port opened",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
