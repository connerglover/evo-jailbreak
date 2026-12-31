"""Disposable fake/guest controls for the disabled portable GD18 adapter."""

from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

from audit_launcher_registry import ROOT
from preflight_resident_v6_usb import BASELINE_INDEX, baseline
from run_gd11_recovery_physical_candidate import Observation
import run_v7_portable_gd18_gate as gate
from usb_client import load_client
import run_v7_after_gd12_offline as stage


ZIP = ROOT / ".build/v7-portable-check-f7kzikus/first/evo-sdk-release-v7-portable.zip"
GUEST = ROOT / ".build/gd18-entry-guest-vdoypjqf/success/boundary.json"
INFO = (ROOT / ".build/usb-control/v7-gd17-immediate-preflight-2026-12-30-a/"
        "device-info.txt")


def refuse(action, message: str) -> None:
    try:
        action()
    except (RuntimeError, FileExistsError) as exc:
        if message not in str(exc):
            raise RuntimeError("GD18 gate refused for a different reason") from exc
    else:
        raise RuntimeError("GD18 gate accepted invalid/replayed evidence")


def main() -> None:
    output = Path(tempfile.mkdtemp(prefix="portable-gd18-gate-", dir=ROOT / ".build"))
    evidence = output / "evidence"
    evidence.mkdir()
    verified = gate.verify_package(ZIP)
    guest = json.loads(GUEST.read_text(encoding="utf-8"))
    stamp = time.time()
    probes = []
    for index, row in enumerate(guest["preflight"]):
        original = Path(row["screen"])
        copy = evidence / f"probe-{index}.png"
        shutil.copyfile(original, copy)
        probes.append(Observation(row["name"], row["value"],
                                  row["program_sha256"], str(copy),
                                  gate.digest(copy.read_bytes()), stamp + index,
                                  True, True))
    probes = tuple(probes)
    saved = baseline(BASELINE_INDEX, load_client())
    exports = {name: (BASELINE_INDEX.parent / item["filename"]).read_bytes()
               for name, item in saved.items()}
    info = INFO.read_text(encoding="utf-8")
    accepted = gate.verify_snapshot(info, probes, evidence, exports, now=stamp + 2)
    refuse(lambda: gate.verify_snapshot(info.replace("3510710", "3510711"),
                                        probes, evidence, exports, now=stamp + 2), "identity")
    refuse(lambda: gate.verify_snapshot(info, (replace(probes[0], value=81), probes[1]),
                                        evidence, exports, now=stamp + 2), "GDNEXT")
    refuse(lambda: gate.verify_snapshot(info, (probes[0], replace(probes[1], value=0)),
                                        evidence, exports, now=stamp + 2), "GDBK18")
    refuse(lambda: gate.verify_snapshot(info, (replace(probes[0], captured_at=stamp - 301),
                                              probes[1]), evidence, exports,
                                        now=stamp + 2), "stale")
    changed = dict(exports)
    first = next(iter(changed))
    changed[first] = changed[first][:-1] + bytes((changed[first][-1] ^ 1,))
    refuse(lambda: gate.verify_snapshot(info, probes, evidence, changed,
                                        now=stamp + 2), "backup")
    parent = stage.reviewed_parent(gate.STAGE)
    with patch.object(stage, "reviewed_parent", return_value={**parent, "sha256": "0" * 64}):
        refuse(lambda: gate.verify_package(ZIP), "parent")
    receipt = output / "one-use-review.json"
    reviewed = gate.review_once(ZIP, info, probes, evidence, exports, receipt,
                                now=stamp + 2)
    before = receipt.read_bytes()
    refuse(lambda: gate.review_once(ZIP, info, probes, evidence, exports,
                                    receipt, now=stamp + 2), "already exists")
    if receipt.read_bytes() != before:
        raise RuntimeError("replay changed the one-use review receipt")
    if reviewed["zip_sha256"] != verified["zip_sha256"]:
        raise RuntimeError("offline receipt did not bind the portable ZIP")
    cli = ROOT / "tools/run_v7_portable_gd18_gate.py"
    for args in (("--port", "COM_FAKE", "--install"), ("--probe",)):
        result = subprocess.run([sys.executable, str(cli), "--zip", str(ZIP), *args],
                                capture_output=True, text=True)
        if result.returncode != 2 or "physical USB modes are disabled" not in result.stderr:
            raise RuntimeError("GD18 gate CLI failed to refuse physical mode")
    summary = {"scope": "offline fake and guest screenshot controls; no COM4",
               "portable_zip_sha256": verified["zip_sha256"],
               "GD17_parent_sha256": accepted["parent_certificate_sha256"],
               "GDNEXT": probes[0].value, "GDBK18": probes[1].value,
               "archive_exports": accepted["matched_archive_variables"],
               "wrong_identity_status_block_stale_export_parent_refused": True,
               "one_use_replay_refused": True, "physical_cli_refused": True,
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
