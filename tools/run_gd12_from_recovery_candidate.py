"""Disabled physical GD12 continuation from the distinct GD11 certificate.

The injected protocol is exercised offline. This file has no port-taking CLI,
and its physical writer guard is false. An interrupted writer leaves a durable
one-use intent; never infer success or retry from a transport exception.
"""

from __future__ import annotations

from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import tempfile
import time

from audit_launcher_registry import ROOT
from build_resident_v7_block_probe import build as build_probe
from resident_block_ocr import decode_block
from resident_status_ocr import decode as decode_status
from validate_gd11_recovery_writer import native_result
from validate_gd12_recovery_parent import (
    checked_transport_events, validate as validate_parent)
import run_gd11_recovery_candidate as original
import run_gd11_recovery_physical_candidate as recovery
import run_gd12_offline_candidate as artifacts
import run_resident_v7_usb as v7


PHYSICAL_GD12_ENABLED = False
CLAIM = recovery.offline.ORIGINAL / "GD12-after-GDR11-one-use-claim.json"
BOUNDARY = recovery.offline.ORIGINAL / "GD12-after-GDR11-boundary.json"
EVIDENCE = recovery.offline.BASE / "v7-gd12-after-gdr11-2026-12-30-a"
MARKER = "GD12-evidence-one-use-marker.json"
MAX_PROBE_AGE = 300


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def package_guard() -> dict:
    pins = artifacts.checked_artifacts()
    with tempfile.TemporaryDirectory(prefix="gd12-independent-probe-",
                                     dir=ROOT / ".build") as temporary:
        generated = build_probe(12, Path(temporary) / "probe")
        if (generated["program_sha256"] != artifacts.PROBE_SHA256 or
                Path(generated["program"]).read_bytes() != artifacts.PROBE.read_bytes()):
            raise RuntimeError("GDBK12 does not match independent package rebuild")
    return pins


def checked(value: recovery.Observation, name: str, expected: int,
            program_sha256: str, folder: Path, *, now: float,
            after: float = 0) -> None:
    screen = Path(value.screen)
    if (value.name != name or value.value != expected or
            value.program_sha256 != program_sha256 or
            not value.before_run or not value.result_captured or
            not screen.is_file() or screen.resolve().parent != folder.resolve() or
            digest(screen) != value.screen_sha256 or
            not after <= value.captured_at <= now or
            now - value.captured_at > MAX_PROBE_AGE):
        raise RuntimeError(f"fresh {name}={expected} result evidence differs")
    decoder = (decode_block if name == "GDBK12" else
               native_result if name == "GD12" else decode_status)
    if decoder(screen) != expected:
        raise RuntimeError(f"{name} result screenshot OCR differs")


class PhysicalBackend(recovery.PhysicalBackend):
    """Concrete future USB adapter; the GD12 writer is hard-disabled."""

    PROGRAMS = {"GDNEXT": (v7.PACKAGE / "GDNEXT.py", original.GDNEXT_PROGRAM),
                "GDBK12": (artifacts.PROBE, artifacts.PROBE_SHA256),
                "GD12": (artifacts.WRITER, artifacts.WRITER_SHA256)}

    def _capture12(self, name: str, decoder) -> recovery.Observation:
        program, expected = self.PROGRAMS[name]
        if digest(program) != expected:
            raise RuntimeError(f"{name} program hash differs")
        before = len(self.journal.read_text(encoding="utf-8").splitlines()) if self.journal.exists() else 0
        screen = self.run_program(program, name, f"gd12-after-gdr11-{name.lower()}")
        rows = [json.loads(line) for line in self.journal.read_text(
            encoding="utf-8").splitlines()][before:]
        starts = [r for r in rows if r.get("event") == "before_run"]
        results = [r for r in rows if r.get("event") == "result_captured"]
        paired = (len(starts) == len(results) == 1 and
                  starts[0].get("label") == results[0].get("label") and
                  results[0].get("screenshot") == str(screen) and
                  results[0].get("sha256") == digest(screen))
        return recovery.Observation(name, decoder(screen), expected, str(screen),
                                    digest(screen), time.time(), paired, paired)

    def observe(self, name: str) -> recovery.Observation:
        if name not in ("GDNEXT", "GDBK12"):
            raise RuntimeError("unknown GD12 read-only probe")
        return self._capture12(name, decode_block if name == "GDBK12" else decode_status)

    def writer(self, program: Path) -> recovery.Observation:
        if not PHYSICAL_GD12_ENABLED:
            raise RuntimeError("physical GD12 writer remains disabled")
        if self.port != "COM4":
            raise RuntimeError("GD12 writer needs the reviewed COM4 port")
        if program.resolve() != artifacts.WRITER.resolve():
            raise RuntimeError("GD12 writer path differs")
        return self._capture12("GD12", native_result)


def run_injected(backend, *, claim: Path = CLAIM, boundary: Path = BOUNDARY,
                 evidence: Path = EVIDENCE,
                 parent_certificate: Path = recovery.CERTIFICATE,
                 parent_claim: Path = recovery.CLAIM,
                 parent_evidence: Path = recovery.RECOVERY_OUTPUT,
                 fake_fixture: bool = False, testing_guest: bool = False,
                 entry_claimed_evidence: bool = False, clock=time.time) -> dict:
    """Inject a disposable backend; physical dispatch is intentionally blocked."""
    if testing_guest:
        if (fake_fixture or not entry_claimed_evidence or
                not isinstance(backend, PhysicalBackend) or
                backend.port != "GUEST-ONLY" or
                evidence.resolve().is_relative_to(original.BASE.resolve()) or
                not evidence.resolve().is_relative_to((ROOT / ".build").resolve()) or
                parent_certificate != recovery.CERTIFICATE or
                parent_claim != recovery.CLAIM or
                parent_evidence != recovery.RECOVERY_OUTPUT):
            raise RuntimeError("integrated GD12 guest path differs")
    elif not fake_fixture:
        if not PHYSICAL_GD12_ENABLED:
            raise RuntimeError("physical GD12 continuation remains disabled")
        if not entry_claimed_evidence:
            raise RuntimeError("physical GD12 needs an exclusive one-use entry claim")
        if not isinstance(backend, PhysicalBackend) or backend.port != "COM4":
            raise RuntimeError("GD12 physical backend or port differs")
        if (claim != CLAIM or boundary != BOUNDARY or evidence != EVIDENCE or
                parent_certificate != recovery.CERTIFICATE or
                parent_claim != recovery.CLAIM or
                parent_evidence != recovery.RECOVERY_OUTPUT):
            raise RuntimeError("physical GD12 evidence paths differ")
    elif (isinstance(backend, PhysicalBackend) or
          entry_claimed_evidence or
          getattr(backend, "port", None) is not None or
          claim.resolve() == CLAIM.resolve() or boundary.resolve() == BOUNDARY.resolve() or
          evidence.resolve() == EVIDENCE.resolve() or
          evidence.resolve().is_relative_to(original.BASE.resolve())):
        raise RuntimeError("fake GD12 trial cannot use physical adapter or fixed paths")
    pins = package_guard()
    parent = validate_parent(parent_certificate, parent_claim,
                             fake_fixture=fake_fixture,
                             fake_evidence_dir=parent_evidence if fake_fixture else None)
    parent_sha = parent["parent_certificate_sha256"]
    original_pins = original.verify_static()
    if (claim.exists() or boundary.exists() or
            (evidence.exists() and not entry_claimed_evidence)):
        raise RuntimeError("GD12 claim, boundary, or evidence exists; never replay")
    if testing_guest and (not evidence.is_dir() or
                          {p.name for p in evidence.iterdir()} != {"working.flash"}):
        raise RuntimeError("integrated guest evidence was not freshly claimed")
    if entry_claimed_evidence and not testing_guest and (
            not evidence.is_dir() or any(evidence.iterdir())):
        raise RuntimeError("GD12 entry evidence was not freshly claimed")
    if backend.identity_sha256() != parent["device_identity_sha256"] or backend.ram_python_names():
        raise RuntimeError("GD12 identity or RAM Python boundary differs")
    if not entry_claimed_evidence:
        evidence.mkdir(parents=True, exist_ok=False)
        recovery.sync_directory(evidence.parent)
    marker = evidence / MARKER
    try:
        if backend.backup_count() != 13:
            raise RuntimeError("13 visible Archive exports differ before GD12")
        observations = []
        for name, expected, program in (("GDNEXT", 76, original.GDNEXT_PROGRAM),
                                        ("GDBK12", 42, artifacts.PROBE_SHA256)):
            value = backend.observe(name)
            checked(value, name, expected, program, evidence, now=clock())
            observations.append(value)
            if backend.ram_python_names() != [name]:
                raise RuntimeError(f"{name} RAM name differs before cleanup")
            backend.cleanup(name)
            if backend.ram_python_names():
                raise RuntimeError(f"{name} RAM cleanup did not finish")
        if observations[1].captured_at < observations[0].captured_at:
            raise RuntimeError("GDBK12 predates GDNEXT76")
        if (backend.backup_count() != 13 or
                backend.identity_sha256() != parent["device_identity_sha256"]):
            raise RuntimeError("backup or identity changed before GD12 writer")
        for value, name, expected, program in zip(
                observations, ("GDNEXT", "GDBK12"), (76, 42),
                (original.GDNEXT_PROGRAM, artifacts.PROBE_SHA256)):
            checked(value, name, expected, program, evidence, now=clock())
        checked_transport_events(evidence / "events.jsonl",
                                 [asdict(x) for x in observations])
        if (backend.ram_python_names() or original.verify_static() != original_pins or
                validate_parent(parent_certificate, parent_claim,
                                fake_fixture=fake_fixture,
                                fake_evidence_dir=parent_evidence if fake_fixture else None
                                )["parent_certificate_sha256"] != parent_sha):
            raise RuntimeError("GD11 recovery parent changed before GD12 writer")
        payload = {"kind": "GD12_from_distinct_GDR11_one_use_v1",
                   "parent_certificate_sha256": parent_sha,
                   "device_identity_sha256": parent["device_identity_sha256"],
                   "package_sha256": parent["package_sha256"],
                   "artifacts": pins,
                   "preflight": [asdict(x) for x in observations],
                   "archive_exports": 13}
        recovery.create_once(marker, payload)
        recovery.create_once(claim, {**payload, "evidence_marker_sha256": digest(marker)})
        writer_started = clock()
        result = backend.writer(artifacts.WRITER)
        checked(result, "GD12", 42, artifacts.WRITER_SHA256, evidence,
                now=clock(), after=writer_started)
        if backend.ram_python_names() != ["GD12"]:
            raise RuntimeError("GD12 RAM name differs before cleanup")
        backend.cleanup("GD12")
        if backend.ram_python_names():
            raise RuntimeError("GD12 RAM cleanup did not finish")
        post = backend.observe("GDNEXT")
        checked(post, "GDNEXT", 77, original.GDNEXT_PROGRAM, evidence,
                now=clock(), after=writer_started)
        if backend.ram_python_names() != ["GDNEXT"]:
            raise RuntimeError("GD12 postflight RAM name differs")
        backend.cleanup("GDNEXT")
        if (backend.ram_python_names() or backend.backup_count() != 13 or
                backend.identity_sha256() != parent["device_identity_sha256"] or
                original.verify_static() != original_pins or
                validate_parent(parent_certificate, parent_claim,
                                fake_fixture=fake_fixture,
                                fake_evidence_dir=parent_evidence if fake_fixture else None
                                )["parent_certificate_sha256"] != parent_sha):
            raise RuntimeError("GD12 postflight backup, identity, or parent differs")
        checked_transport_events(evidence / "events.jsonl",
                                 [asdict(x) for x in [*observations, result, post]])
        certificate = {**payload, "kind": "distinct_GD12_after_GDR11_boundary_v1",
                       "evidence_marker_sha256": digest(marker),
                       "claim_sha256": digest(claim),
                       "writer_started_at": writer_started,
                       "writer_result": asdict(result),
                       "postflight": asdict(post), "GDNEXT": 77}
        recovery.create_once(boundary, certificate)
        return certificate
    finally:
        if original.verify_static() != original_pins or digest(parent_certificate) != parent_sha:
            raise RuntimeError("original GD11 or recovery certificate changed during GD12")


if __name__ == "__main__":
    print(json.dumps({"physical_GD12_enabled": PHYSICAL_GD12_ENABLED,
                      "fixed_parent_boundary_valid": validate_parent()["GDNEXT"] == 76,
                      "GD12_claim_exists": CLAIM.exists(),
                      "GD12_evidence_exists": EVIDENCE.exists(),
                      "scope": "read-only candidate status; no port or writer CLI"},
                     indent=2))
