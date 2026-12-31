"""Offline reconciliation of the spent GD23 RAM-only transfer.

This reads saved files only. It never opens USB, runs Python on the calculator,
or replays the spent transfer claim.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys

from audit_launcher_registry import ROOT
from plan_v7_gd19_dual_dispatch import physical_baselines, read_bundle, sha
from preflight_resident_v6_usb import parse_directory
import run_gd23_assisted_gdbk_transfer_candidate as transfer
import run_resident_v7_usb as v7
from usb_client import load_client


PASSIVE = ROOT / ".build/usb-control/gd23-assisted-transfer-after-failure-2026-12-30-a"
EXPORT_SHA256 = "ec0367dabae7e647a79ff32f61c17905c5e707f164f8f4086e715224beeb1a42"


def verify_export(raw: bytes, source: str, client) -> dict:
    """Require a valid, source-identical program and the observed one-byte tail."""
    if sha(raw) != EXPORT_SHA256:
        raise RuntimeError("GDBK23 saved export hash differs")
    if client.evo_checksum(raw[:-2]) != int.from_bytes(raw[-2:], "big"):
        raise RuntimeError("GDBK23 export checksum differs")
    parsed = client.cbor_loads(raw[:-2], reject_duplicate_keys=True)
    data = parsed["data"]
    expected = client.build_appvar("GDBK23", source)
    if (parsed["metaData"]["type"] != 15 or parsed["size"] != len(data) or
            len(expected) != 4403 or len(data) != 4404 or
            data != expected + b"\x62"):
        raise RuntimeError("GDBK23 export is not the exact sent source plus observed tail")
    return {"source_appvar_bytes": len(expected), "exported_data_bytes": len(data),
            "observed_trailing_byte": "0x62", "export_sha256": sha(raw)}


def verify() -> dict:
    client = load_client()
    if sha(transfer.PROGRAM.read_bytes()) != transfer.PROGRAM_SHA256:
        raise RuntimeError("source-built GDBK23 file differs")
    claim_path = transfer.OUTPUT / "claim.json"
    if not transfer.LOCK.is_file() or not claim_path.is_file() or \
            (transfer.OUTPUT / "receipt.json").exists():
        raise RuntimeError("spent transfer lock/claim state differs")
    claim = json.loads(claim_path.read_text(encoding="utf-8"))
    if claim.get("program_sha256") != transfer.PROGRAM_SHA256 or \
            claim.get("lock_sha256") != sha(transfer.LOCK.read_bytes()):
        raise RuntimeError("spent transfer claim does not bind source and lock")
    before = parse_directory((transfer.OUTPUT / "before-directory.txt").read_text())
    clean = parse_directory((transfer.OUTPUT / "cleaned-directory.txt").read_text())
    after = parse_directory((PASSIVE / "directory.txt").read_text())
    expected_row = ("GDBK23", 15, 4404, "RAM")
    if (before != tuple(sorted((*clean, transfer.OLD_RAM))) or
            after != tuple(sorted((*clean, expected_row))) or
            v7.checked_identity((PASSIVE / "device-info.txt").read_text()) !=
            claim["identity_sha256"]):
        raise RuntimeError("saved post-transfer identity or directory differs")
    baseline = physical_baselines(read_bundle())
    for name, expected in baseline.items():
        path = transfer.OUTPUT / f"before-{name}.bin"
        if path.read_bytes() != expected or claim["exports_before"][name] != sha(expected):
            raise RuntimeError(f"pre-transfer physical baseline {name} differs")
    result = verify_export((PASSIVE / "GDBK23.8py2").read_bytes(),
                           transfer.PROGRAM.read_text(encoding="utf-8"), client)
    result.update({"status": "SAVED_RAM_EXPORT_MATCHES_SOURCE",
                   "archive_exports_before": len(baseline),
                   "archive_exports_after": "not yet captured",
                   "GDBK23_run": "not yet evidenced",
                   "spent_claim_sha256": sha(claim_path.read_bytes())})
    return result


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        client = load_client()
        raw = (PASSIVE / "GDBK23.8py2").read_bytes()
        source = transfer.PROGRAM.read_text(encoding="utf-8")
        verify_export(raw, source, client)
        for damaged, candidate_source in ((raw[:-3] + bytes([raw[-3] ^ 1]) + raw[-2:], source),
                                          (raw, source + "x")):
            try:
                verify_export(damaged, candidate_source, client)
            except RuntimeError:
                pass
            else:
                raise RuntimeError("damaged export or changed source was accepted")
        print("GD23 saved export: positive and two refusal controls passed")
    elif not sys.argv[1:]:
        print(json.dumps(verify(), indent=2))
    else:
        raise SystemExit("usage: verify_gd23_assisted_transfer_export.py [--self-test]")
