"""Disabled one-use physical GD23 postwrite readback; disposable guest entry.

The candidate has no physical backend or port argument. A future reviewed
physical adapter would need a separate implementation and enable decision.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, replace
import json
from pathlib import Path
import time

from audit_launcher_registry import ROOT
from plan_v7_gd19_dual_dispatch import physical_baselines, read_bundle, sha
from validate_v7_after_gd12_offline import GuestStageBackend
from validate_gd12_recovery_parent import checked_transport_events
from validate_v7_gd19_probe_evidence import postreadback_receipt, source_contract
import run_gd11_recovery_candidate as original
import run_gd11_recovery_physical_candidate as recovery
import run_v7_after_gd12_offline as offline
import run_resident_v7_usb as v7


PHYSICAL_EXECUTION_ENABLED = False
STAGE = 23
PHYSICAL_OUTPUT = original.BASE / "v7-data-after-gd12-2026-12-30-a/GD23-postreadback"
PHYSICAL_LOCK = original.BASE / "GD23-postreadback-one-use-lock.json"
GUEST_BOUNDARY = ROOT / ".build/v7-gd23-after-gd22-mi6ichnr/success/boundary.json"
GUEST_BOUNDARY_SHA = "0ce925bcc70d06945ae8ad93a6c0e41bbde0643066a6556d38ab429484bc95f3"
GUEST_SOURCE_SHA = "f4204269dd8816111f0b9864333404959eee4fcd03d08998e551669895c36f3e"
PHYSICAL_GD22_SHA = "9229d5452033e0a469761177b98800d11fa9ecfc6db9145f49485ab9ec172ee6"


def checked_guest_boundary(contract: dict) -> dict:
    """Bind saved GD23 guest writer evidence to the audited GD22 parent."""
    if sha(GUEST_BOUNDARY.read_bytes()) != GUEST_BOUNDARY_SHA:
        raise RuntimeError("saved GD23 guest certificate differs")
    cert = json.loads(GUEST_BOUNDARY.read_text(encoding="utf-8"))
    evidence = GUEST_BOUNDARY.parent / "evidence"
    if (cert.get("stage") != STAGE or cert.get("GDNEXT") != 88 or
            cert.get("parent_certificate_sha256") != PHYSICAL_GD22_SHA or
            offline.REVIEWED_PARENT_SHA256.get(STAGE) != PHYSICAL_GD22_SHA or
            offline.reviewed_parent(STAGE)["sha256"] != PHYSICAL_GD22_SHA or
            cert.get("writer_sha256") != contract["writer_sha256"] or
            cert.get("probe_sha256") != contract["block_probe_sha256"] or
            cert.get("archive_exports") != 13 or
            cert.get("claim_sha256") != offline.digest(GUEST_BOUNDARY.parent / "claim.json") or
            cert.get("evidence_marker_sha256") != offline.digest(evidence / "stage-marker.json")):
        raise RuntimeError("saved GD23 guest certificate contract differs")
    probes = cert.get("preflight")
    if not isinstance(probes, list) or len(probes) != 2:
        raise RuntimeError("saved GD23 guest probes missing")
    first = offline._historical_observation(probes[0], "GDNEXT", 87,
                                             contract["status_sha256"], evidence)
    second = offline._historical_observation(probes[1], "GDBK23", 42,
                                              contract["block_probe_sha256"], evidence,
                                              after=first)
    started = cert.get("writer_started_at")
    if type(started) not in (float, int) or not 0 <= started - second <= offline.MAX_PROBE_AGE:
        raise RuntimeError("saved GD23 guest writer chronology differs")
    written = offline._historical_observation(cert["writer_result"], "GD23", 42,
                                               contract["writer_sha256"], evidence, after=started)
    post = offline._historical_observation(cert["postflight"], "GDNEXT", 88,
                                            contract["status_sha256"], evidence, after=written)
    checked_transport_events(evidence / "events.jsonl",
                             [*probes, cert["writer_result"], cert["postflight"]])
    return {"post_status_at": post, "certificate_sha256": GUEST_BOUNDARY_SHA}


class GuestReadbackBackend:
    """Exact-type guest bridge; exports are saved physical-content fixtures."""

    __slots__ = ("inner", "baseline", "fault", "export_calls")

    def __init__(self, evidence: Path, source: Path, baseline: dict[str, bytes],
                 *, fault: str | None = None):
        if fault not in (None, "transfer_timeout", "wrong_status", "wrong_block",
                         "post_export_drift"):
            raise ValueError("unknown guest readback fault")
        self.inner = GuestStageBackend(evidence, STAGE, offline.artifacts(STAGE), source)
        self.baseline = dict(baseline)
        self.fault = fault
        self.export_calls = 0

    def identity_sha256(self) -> str:
        return self.inner.identity_sha256()

    def ram_python_names(self) -> list[str]:
        return self.inner.ram_python_names()

    def export_all(self) -> dict[str, bytes]:
        self.export_calls += 1
        result = dict(self.baseline)
        if self.fault == "post_export_drift" and self.export_calls > 1:
            raw = result["EzDcSave"]
            result["EzDcSave"] = bytes([raw[0] ^ 1]) + raw[1:]
        return result

    def observe(self, name: str):
        if self.fault == "transfer_timeout":
            raise TimeoutError("simulated read-only probe transfer ambiguity")
        value = self.inner.observe(name)
        if self.fault == "wrong_status" and name == "GDNEXT":
            return replace(value, value=87)
        if self.fault == "wrong_block" and name == "GDBK23":
            return replace(value, value=43)
        return value

    def cleanup(self, name: str) -> None:
        self.inner.cleanup(name)


def checked_exports(backend: GuestReadbackBackend, baseline: dict[str, bytes]) -> dict[str, str]:
    found = backend.export_all()
    if set(found) != set(baseline) or found != baseline:
        raise RuntimeError("13 readback exports differ from saved physical baseline")
    return {name: sha(found[name]) for name in sorted(found)}


def run_guest_once(source: Path, output: Path, *, fault: str | None = None) -> dict:
    if PHYSICAL_EXECUTION_ENABLED or output.resolve().is_relative_to(original.BASE.resolve()) \
            or not output.resolve().is_relative_to((ROOT / ".build").resolve()):
        raise RuntimeError("physical readback execution is disabled")
    lock = output.parent / f"{output.name}-one-use-lock.json"
    if output.exists() or lock.exists() or PHYSICAL_OUTPUT.exists() or PHYSICAL_LOCK.exists():
        raise RuntimeError("one-use readback output or lock already exists")
    source_bytes = source.read_bytes()
    if sha(source_bytes) != GUEST_SOURCE_SHA:
        raise RuntimeError("disposable GD23 guest source differs")
    manifest = read_bundle()
    baseline = physical_baselines(manifest)
    contract = source_contract(STAGE, manifest)
    target = 16 + int(contract["target_vma"], 16)
    packaged = (v7.PACKAGE / "GCFIXD.data.bin").read_bytes()[STAGE * 256:(STAGE + 1) * 256]
    if (len(packaged) != 256 or sha(packaged) != contract["target_sha256"] or
            source_bytes[target:target + 256] != packaged):
        raise RuntimeError("saved guest GD23 block differs from source package")
    physical = checked_guest_boundary(contract)
    pin = physical["certificate_sha256"]
    boundary = GUEST_BOUNDARY
    if not output.parent.is_dir():
        raise RuntimeError("readback lock parent is missing")
    recovery.create_once(lock, {"kind": "GD23_readback_guest_one_use_lock_v1",
                                "guest_boundary_sha256": pin,
                                "guest_source_sha256": GUEST_SOURCE_SHA})
    output.mkdir(exist_ok=False)
    recovery.sync_directory(output.parent)
    evidence = output / "evidence"
    evidence.mkdir()
    recovery.sync_directory(output)
    recovery.create_once(output / "claim.json", {
        "kind": "GD23_postreadback_guest_claim_v1", "guest_boundary_sha256": pin,
        "guest_source_sha256": GUEST_SOURCE_SHA,
        "GDNEXT_sha256": contract["status_sha256"],
        "GDBK23_sha256": contract["block_probe_sha256"],
        "lock_sha256": offline.digest(lock)})
    # Every failure after this point leaves the sibling lock and claim in place.
    backend = GuestReadbackBackend(evidence, source, baseline, fault=fault)
    if (type(backend) is not GuestReadbackBackend or
            backend.identity_sha256() != json.loads(boundary.read_text())[
                "device_identity_sha256"] or backend.ram_python_names()):
        raise RuntimeError("guest identity or RAM boundary differs")
    first = checked_exports(backend, baseline)
    observations = []
    for name, expected, program in (("GDNEXT", 88, contract["status_sha256"]),
                                    ("GDBK23", 44, contract["block_probe_sha256"])):
        observed = backend.observe(name)
        offline._fresh(observed, name, expected, program, evidence,
                       now=time.time(),
                       after=(physical["post_status_at"] if not observations
                              else observations[-1].captured_at))
        if backend.ram_python_names() != [name]:
            raise RuntimeError("readback probe RAM name differs")
        observations.append(observed)
        backend.cleanup(name)
        if backend.ram_python_names():
            raise RuntimeError("readback probe RAM cleanup differs")
    if checked_exports(backend, baseline) != first:
        raise RuntimeError("postreadback exports differ")
    receipt_file = evidence / "postreadback.json"
    recovery.create_once(receipt_file, {"stage": STAGE,
                                       "boundary_sha256": pin,
                                       "identity_sha256": backend.identity_sha256(),
                                       "exports_before": first,
                                       "exports_after": first,
                                       "status_observation": asdict(observations[0]),
                                       "observation": asdict(observations[1])})
    checked = postreadback_receipt(STAGE, receipt_file, contract,
                                    boundary_sha256=pin,
                                    after=physical["post_status_at"])
    if checked["readback"] != 44:
        raise RuntimeError("postwrite block readback differs")
    result = {"kind": "GD23_postreadback_guest_receipt_v1",
              "guest_boundary_sha256": pin,
              "lock_sha256": offline.digest(lock),
              "claim_sha256": offline.digest(output / "claim.json"),
              "postreadback_sha256": offline.digest(receipt_file),
              "event_log_sha256": checked["event_log_sha256"],
              "GDNEXT": 88, "GDBK23": 44,
              "archive_exports": 13,
              "physical_execution_enabled": PHYSICAL_EXECUTION_ENABLED,
              "scope": "disposable guest GD23 receipt; no physical GD23 certificate yet"}
    recovery.create_once(output / "receipt.json", result)
    return result


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    print(json.dumps({"physical_execution_enabled": PHYSICAL_EXECUTION_ENABLED,
                      "physical_output_exists": PHYSICAL_OUTPUT.exists(),
                      "physical_lock_exists": PHYSICAL_LOCK.exists(),
                      "GD23_guest_boundary_sha256": GUEST_BOUNDARY_SHA,
                      "physical_GD22_boundary_sha256": PHYSICAL_GD22_SHA,
                      "scope": "status only; no port opened"}, indent=2))


if __name__ == "__main__":
    main()
