"""Disabled one-use physical GD21 postwrite readback; disposable guest entry.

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
from plan_v7_gd19_dual_dispatch import GD19_PATH, physical_baselines, read_bundle, sha
from validate_v7_after_gd12_offline import GuestStageBackend
from validate_v7_gd19_probe_evidence import (boundary_receipt,
                                             independent_physical_pin,
                                             postreadback_receipt, source_contract)
import run_gd11_recovery_candidate as original
import run_gd11_recovery_physical_candidate as recovery
import run_v7_after_gd12_offline as offline


PHYSICAL_EXECUTION_ENABLED = False
STAGE = 21
PHYSICAL_OUTPUT = GD19_PATH.parent / "GD21-postreadback"
PHYSICAL_LOCK = original.BASE / "GD21-postreadback-one-use-lock.json"
GUEST_SOURCE_SHA = "2ce4ebe53f9f3a5ca60ef4a8d740ab6678c350cc327abc5a8e0cb1aff6a3248e"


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
            return replace(value, value=84)
        if self.fault == "wrong_block" and name == "GDBK21":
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
        raise RuntimeError("disposable GD21 guest source differs")
    manifest = read_bundle()
    baseline = physical_baselines(manifest)
    contract = source_contract(STAGE, manifest)
    boundary = GD19_PATH.parent / "GD21/boundary.json"
    physical = boundary_receipt(STAGE, boundary, contract, baseline)
    pin = independent_physical_pin(STAGE, boundary)
    if physical["certificate_sha256"] != pin:
        raise RuntimeError("audited physical GD21 pin differs")
    if not output.parent.is_dir():
        raise RuntimeError("readback lock parent is missing")
    recovery.create_once(lock, {"kind": "GD21_readback_guest_one_use_lock_v1",
                                "physical_boundary_sha256": pin,
                                "guest_source_sha256": GUEST_SOURCE_SHA})
    output.mkdir(exist_ok=False)
    recovery.sync_directory(output.parent)
    evidence = output / "evidence"
    evidence.mkdir()
    recovery.sync_directory(output)
    recovery.create_once(output / "claim.json", {
        "kind": "GD21_postreadback_guest_claim_v1", "physical_boundary_sha256": pin,
        "guest_source_sha256": GUEST_SOURCE_SHA,
        "GDNEXT_sha256": contract["status_sha256"],
        "GDBK21_sha256": contract["block_probe_sha256"],
        "lock_sha256": offline.digest(lock)})
    # Every failure after this point leaves the sibling lock and claim in place.
    backend = GuestReadbackBackend(evidence, source, baseline, fault=fault)
    if (type(backend) is not GuestReadbackBackend or
            backend.identity_sha256() != json.loads(boundary.read_text())[
                "device_identity_sha256"] or backend.ram_python_names()):
        raise RuntimeError("guest identity or RAM boundary differs")
    first = checked_exports(backend, baseline)
    observations = []
    for name, expected, program in (("GDNEXT", 86, contract["status_sha256"]),
                                    ("GDBK21", 44, contract["block_probe_sha256"])):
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
    result = {"kind": "GD21_postreadback_guest_receipt_v1",
              "physical_boundary_sha256": pin,
              "lock_sha256": offline.digest(lock),
              "claim_sha256": offline.digest(output / "claim.json"),
              "postreadback_sha256": offline.digest(receipt_file),
              "event_log_sha256": checked["event_log_sha256"],
              "GDNEXT": 86, "GDBK21": 44,
              "archive_exports": 13,
              "physical_execution_enabled": PHYSICAL_EXECUTION_ENABLED,
              "scope": "disposable guest; physical exports/identity modeled from saved evidence"}
    recovery.create_once(output / "receipt.json", result)
    return result


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    print(json.dumps({"physical_execution_enabled": PHYSICAL_EXECUTION_ENABLED,
                      "physical_output_exists": PHYSICAL_OUTPUT.exists(),
                      "physical_lock_exists": PHYSICAL_LOCK.exists(),
                      "GD21_boundary_sha256": offline.REVIEWED_PARENT_SHA256.get(22),
                      "scope": "status only; no port opened"}, indent=2))


if __name__ == "__main__":
    main()
