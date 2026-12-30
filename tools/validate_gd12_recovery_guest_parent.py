"""Replay a saved disposable GD11 recovery guest as a GD12 parent, offline.

This reads the actual guest claim/certificate, then makes an isolated copy for
tamper controls. It never starts a guest, opens USB, or enables a writer.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT
from validate_gd12_recovery_parent import validate, sha


def latest_guest() -> Path:
    candidates = [p for p in (ROOT / ".build").glob("gd11-entry-guest-*")
                  if (p / "summary.json").is_file() and
                  (p / "certificate.json").is_file() and
                  (p / "claim.json").is_file() and
                  (p / "evidence" / "events.jsonl").is_file()]
    if not candidates:
        raise RuntimeError("run validate_gd11_recovery_entry_guest.py first")
    return max(candidates, key=lambda p: (p / "certificate.json").stat().st_mtime)


def rejected(label: str, certificate: Path, claim: Path, evidence: Path) -> None:
    try:
        validate(certificate, claim, fake_fixture=True, fake_evidence_dir=evidence)
    except (RuntimeError, ValueError):
        return
    raise RuntimeError(f"{label} guest evidence was accepted")


def copied_guest(source: Path, target: Path) -> tuple[Path, Path, Path]:
    """Rebase only paths and hashes needed to clone the actual guest evidence."""
    evidence = target / "evidence"
    evidence.mkdir()
    claim = json.loads((source / "claim.json").read_text(encoding="utf-8"))
    cert = json.loads((source / "certificate.json").read_text(encoding="utf-8"))
    marker = json.loads((source / "evidence" / "GD11-recovery-evidence-claim.json")
                        .read_text(encoding="utf-8"))
    observations = [*claim["probes"], cert["writer_result"], cert["postflight"]]
    old_to_new = {}
    for item in observations:
        old = Path(item["screen"])
        new = evidence / old.name
        shutil.copy2(old, new)
        if sha(new) != item["screen_sha256"]:
            raise RuntimeError("saved guest screenshot changed during copy")
        old_to_new[str(old)] = str(new)
        item["screen"] = str(new)
    marker["probes"] = claim["probes"]
    marker_path = evidence / "GD11-recovery-evidence-claim.json"
    marker_path.write_text(json.dumps(marker), encoding="utf-8")
    claim["evidence_marker_sha256"] = sha(marker_path)
    claim_path = target / "claim.json"
    claim_path.write_text(json.dumps(claim), encoding="utf-8")
    cert["recovery_evidence_marker_sha256"] = sha(marker_path)
    cert["recovery_claim_sha256"] = sha(claim_path)
    cert["recovery_evidence_dir"] = str(evidence.resolve())
    cert_path = target / "certificate.json"
    cert_path.write_text(json.dumps(cert), encoding="utf-8")
    rows = [json.loads(line) for line in (source / "evidence" / "events.jsonl")
            .read_text(encoding="utf-8").splitlines()]
    for row in rows:
        if row.get("event") == "result_captured":
            row["screenshot"] = old_to_new[row["screenshot"]]
    (evidence / "events.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    return cert_path, claim_path, evidence


def main(source: Path) -> dict:
    source = source.resolve()
    cert = source / "certificate.json"
    claim = source / "claim.json"
    evidence = source / "evidence"
    parent = validate(cert, claim, fake_fixture=True, fake_evidence_dir=evidence)
    if parent["GDNEXT"] != 76 or parent["archive_exports"] != 13:
        raise RuntimeError("saved guest did not reach GD11 recovery boundary")
    try:
        validate(cert, claim, fake_evidence_dir=evidence)
    except RuntimeError as exc:
        if "test-only" not in str(exc):
            raise RuntimeError("physical path guard refused for another reason") from exc
    else:
        raise RuntimeError("guest path override escaped the test-only guard")
    with tempfile.TemporaryDirectory(prefix="gd12-parent-guest-", dir=ROOT / ".build") as name:
        test_cert, test_claim, test_evidence = copied_guest(source, Path(name))
        if validate(test_cert, test_claim, fake_fixture=True,
                    fake_evidence_dir=test_evidence)["GDNEXT"] != 76:
            raise RuntimeError("copied guest boundary was refused")
        original_claim = test_claim.read_bytes()
        test_claim.write_bytes(original_claim + b" ")
        rejected("tampered claim", test_cert, test_claim, test_evidence)
        test_claim.write_bytes(original_claim)

        writer = Path(json.loads(test_cert.read_text(encoding="utf-8"))
                      ["writer_result"]["screen"])
        original_screen = writer.read_bytes()
        writer.write_bytes(b"tampered")
        rejected("tampered screenshot", test_cert, test_claim, test_evidence)
        writer.write_bytes(original_screen)

        events = test_evidence / "events.jsonl"
        original_events = events.read_bytes()
        events.write_bytes(original_events +
                           b'{"event":"before_run","label":"replay"}\n')
        rejected("extra run event", test_cert, test_claim, test_evidence)
        events.write_bytes(original_events)
    return {"scope": "saved disposable guest only; no COM4 or writer",
            "guest": str(source), "GDNEXT": 76, "archive_exports": 13,
            "tampered_claim_screen_events_refused": True,
            "historical_parent_certificate_sha256": parent["parent_certificate_sha256"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--guest-output", type=Path, default=None)
    args = parser.parse_args()
    print(json.dumps(main(args.guest_output or latest_guest()), indent=2))
