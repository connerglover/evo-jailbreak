"""One-use GD13 physical entry after the audited GD12 boundary.

No port is opened by default. The injected guest path exercises this exact
protocol without a serial device. Physical use requires the reviewed token.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import time

from audit_launcher_registry import ROOT
from validate_gd12_recovery_parent import checked_transport_events
import run_gd11_recovery_candidate as original
import run_gd11_recovery_physical_candidate as recovery
import run_v7_after_gd12_offline as offline
import run_resident_v7_usb as v7


STAGE = 13
PHYSICAL_WRITER_ENABLED = True
ENTRY_PHYSICAL_ENABLED = True
CONTROLLER = ROOT / "tools/run_v7_after_gd12_offline.py"
CONTROLLER_SHA256 = "bf13ca2f675e36b43dff5bd5a7f622e6a47f19af56d9c67285611a3ddf5ce4ef"
VALIDATOR = ROOT / "tools/validate_v7_after_gd12_offline.py"
VALIDATOR_SHA256 = "a2b12f454e8ab17ad996abfd66c7840d2cee84394492b9fd7771a4f417cb4685"
ENTRY_VALIDATOR = ROOT / "tools/validate_gd13_physical_entry_guest.py"
ENTRY_VALIDATOR_SHA256 = "57a213677eaa33557d07bfa54d1116f6dc462cc8c8d6fd5483b1102b8190c0a9"
GD12_BOUNDARY_SHA256 = "55f3d4a94f7dcae6860443856be7d5e40f5f809afd9dbf7e689674a04782be39"
OUTPUT = offline.stage_output(STAGE)
EVIDENCE = OUTPUT / "evidence"
CLAIM = OUTPUT / "claim.json"
BOUNDARY = OUTPUT / "boundary.json"
ENTRY_LOCK = original.BASE / "GD13-after-GD12-one-use-entry-lock.json"
ARM_TOKEN = ("GD13-AFTER-GD12-ONE-USE-" + CONTROLLER_SHA256[:16] + "-" +
             VALIDATOR_SHA256[:16] + "-" + ENTRY_VALIDATOR_SHA256[:16])


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def checked_program_pins() -> None:
    if (source_digest(CONTROLLER) != CONTROLLER_SHA256 or
            source_digest(VALIDATOR) != VALIDATOR_SHA256 or
            source_digest(ENTRY_VALIDATOR) != ENTRY_VALIDATOR_SHA256):
        raise RuntimeError("reviewed GD13 offline controller or validator differs")


def verify_gate() -> tuple[dict, dict]:
    checked_program_pins()
    parent = offline.reviewed_parent(STAGE)
    package = offline.artifacts(STAGE)
    if (parent["sha256"] != GD12_BOUNDARY_SHA256 or
            digest(offline.GD12_BOUNDARY) != GD12_BOUNDARY_SHA256 or
            OUTPUT.exists() or ENTRY_LOCK.exists()):
        raise RuntimeError("GD12 boundary or fixed one-use GD13 paths differ")
    return parent, package


class PhysicalStageBackend(offline.StageBackend):
    """Concrete GD13 adapter with an exact stage and artifact gate."""

    def __init__(self, port: str, evidence: Path):
        super().__init__(port, evidence, STAGE, offline.artifacts(STAGE))

    def writer(self):
        if not PHYSICAL_WRITER_ENABLED or not ENTRY_PHYSICAL_ENABLED:
            raise RuntimeError("physical GD13 writer remains disabled")
        if self.port != "COM4" or self.index != STAGE or \
                digest(self.package["writer"]) != self.package["writer_sha256"]:
            raise RuntimeError("GD13 port, stage, or writer artifact differs")
        return self._capture("GD13", self.package["writer"],
                             self.package["writer_sha256"], offline.native_result)


def run_injected(backend, *, output: Path = OUTPUT, evidence: Path = EVIDENCE,
                 testing_guest: bool = False, entry_claimed: bool = False,
                 clock=time.time) -> dict:
    """Run one stage, preserving the claim on every ambiguous writer result."""
    if not entry_claimed:
        raise RuntimeError("GD13 requires an exclusive entry claim")
    if testing_guest:
        if (not isinstance(backend, offline.StageBackend) or
                getattr(backend, "port", None) != "GUEST-ONLY" or
                not output.resolve().is_relative_to((ROOT / ".build").resolve()) or
                output.resolve().is_relative_to(original.BASE.resolve()) or
                output == OUTPUT or evidence != output / "evidence" or
                not evidence.is_dir() or
                {path.name for path in evidence.iterdir()} != {"working.flash"}):
            raise RuntimeError("GD13 guest entry paths or backend differ")
    elif (not ENTRY_PHYSICAL_ENABLED or not PHYSICAL_WRITER_ENABLED or
          type(backend) is not PhysicalStageBackend or backend.port != "COM4" or
          output != OUTPUT or evidence != EVIDENCE or
          not evidence.is_dir() or any(evidence.iterdir()) or
          not ENTRY_LOCK.is_file()):
        raise RuntimeError("physical GD13 entry or writer remains disabled")
    parent, package = verify_parent_and_package()
    original_pin = original.verify_static()
    claim, marker, boundary = output / "claim.json", evidence / "stage-marker.json", output / "boundary.json"
    if claim.exists() or marker.exists() or boundary.exists():
        raise RuntimeError("GD13 one-use claim or marker exists; never replay")
    if backend.identity_sha256() != parent["device_identity_sha256"] or backend.ram_python_names():
        raise RuntimeError("GD13 identity or RAM Python boundary differs")
    try:
        if backend.backup_count() != 13:
            raise RuntimeError("13 visible Archive exports differ before GD13")
        observations = []
        for name, expected, program in (("GDNEXT", 77, original.GDNEXT_PROGRAM),
                                         ("GDBK13", 42, package["probe_sha256"])):
            value = backend.observe(name)
            offline._fresh(value, name, expected, program, evidence, now=clock())
            observations.append(value)
            if backend.ram_python_names() != [name]:
                raise RuntimeError(f"{name} RAM boundary differs")
            backend.cleanup(name)
            if backend.ram_python_names():
                raise RuntimeError(f"{name} RAM cleanup did not finish")
        if observations[1].captured_at < observations[0].captured_at:
            raise RuntimeError("GDBK13 predates GDNEXT77")
        if backend.backup_count() != 13 or backend.identity_sha256() != parent["device_identity_sha256"]:
            raise RuntimeError("GD13 backup or identity changed before writer")
        for value, name, expected, program in zip(
                observations, ("GDNEXT", "GDBK13"), (77, 42),
                (original.GDNEXT_PROGRAM, package["probe_sha256"])):
            offline._fresh(value, name, expected, program, evidence, now=clock())
        checked_transport_events(evidence / "events.jsonl", [asdict(x) for x in observations])
        checked_program_pins()
        if (backend.ram_python_names() or offline.reviewed_parent(STAGE)["sha256"] !=
                parent["sha256"] or original.verify_static() != original_pin):
            raise RuntimeError("GD12 parent or original evidence changed before writer")
        payload = {"kind": "v7_data_after_GD12_one_use_v1", "stage": STAGE,
                   "parent_certificate_sha256": parent["sha256"],
                   "device_identity_sha256": parent["device_identity_sha256"],
                   "package_sha256": parent["package_sha256"],
                   "probe_sha256": package["probe_sha256"],
                   "writer_sha256": package["writer_sha256"],
                   "preflight": [asdict(x) for x in observations], "archive_exports": 13}
        recovery.create_once(marker, payload)
        recovery.create_once(claim, {**payload, "evidence_marker_sha256": digest(marker)})
        started = clock()
        result = backend.writer()
        offline._fresh(result, "GD13", 42, package["writer_sha256"],
                       evidence, now=clock(), after=started)
        if backend.ram_python_names() != ["GD13"]:
            raise RuntimeError("GD13 writer RAM boundary differs")
        backend.cleanup("GD13")
        if backend.ram_python_names():
            raise RuntimeError("GD13 writer RAM cleanup did not finish")
        post = backend.observe("GDNEXT")
        offline._fresh(post, "GDNEXT", 78, original.GDNEXT_PROGRAM,
                       evidence, now=clock(), after=started)
        if backend.ram_python_names() != ["GDNEXT"]:
            raise RuntimeError("GD13 postflight RAM boundary differs")
        backend.cleanup("GDNEXT")
        if (backend.ram_python_names() or backend.backup_count() != 13 or
                backend.identity_sha256() != parent["device_identity_sha256"] or
                offline.reviewed_parent(STAGE)["sha256"] != parent["sha256"] or
                original.verify_static() != original_pin):
            raise RuntimeError("GD13 postflight backup, identity, or parent differs")
        checked_transport_events(evidence / "events.jsonl",
                                 [asdict(x) for x in [*observations, result, post]])
        checked_program_pins()
        completed = {**payload, "kind": "v7_data_after_GD12_boundary_v1",
                     "evidence_marker_sha256": digest(marker), "claim_sha256": digest(claim),
                     "writer_started_at": started, "writer_result": asdict(result),
                     "postflight": asdict(post), "GDNEXT": 78}
        recovery.create_once(boundary, completed)
        return completed
    finally:
        if (original.verify_static() != original_pin or
                digest(offline.GD12_BOUNDARY) != GD12_BOUNDARY_SHA256):
            raise RuntimeError("original or GD12 parent evidence changed during GD13")


def verify_parent_and_package() -> tuple[dict, dict]:
    parent = offline.reviewed_parent(STAGE)
    package = offline.artifacts(STAGE)
    if parent["sha256"] != GD12_BOUNDARY_SHA256:
        raise RuntimeError("GD12 parent pin differs")
    return parent, package


def enter_once(*, port: str, arm_token: str, output: Path,
               backend_factory, testing_guest: bool = False) -> dict:
    if not port or arm_token != ARM_TOKEN:
        raise RuntimeError("exact reviewed GD13 arm token and port required")
    if testing_guest:
        if (port != "GUEST-NO-PORT" or backend_factory is PhysicalStageBackend or
                output.resolve().is_relative_to(original.BASE.resolve()) or
                not output.resolve().is_relative_to((ROOT / ".build").resolve()) or
                output == OUTPUT):
            raise RuntimeError("GD13 test entry must use disposable guest backend")
    elif (not ENTRY_PHYSICAL_ENABLED or not PHYSICAL_WRITER_ENABLED or
          port != "COM4" or output != OUTPUT or backend_factory is not PhysicalStageBackend):
        raise RuntimeError("GD13 physical entry and writer remain disabled")
    verify_gate()
    if output.exists():
        raise RuntimeError("GD13 output already exists; never replay")
    if not testing_guest:
        recovery.create_once(ENTRY_LOCK, {"kind": "GD13_one_use_entry_lock_v1",
                                          "GD12_boundary_sha256": GD12_BOUNDARY_SHA256,
                                          "controller_sha256": CONTROLLER_SHA256})
    output.mkdir(parents=True, exist_ok=False)
    recovery.sync_directory(output.parent)
    evidence = output / "evidence"
    evidence.mkdir()
    recovery.sync_directory(output)
    backend = backend_factory(port, evidence)
    return run_injected(backend, output=output, evidence=evidence,
                        testing_guest=testing_guest, entry_claimed=True)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port")
    parser.add_argument("--arm-token")
    args = parser.parse_args(argv)
    if args.port is None and args.arm_token is None:
        print(json.dumps({"physical_entry_enabled": ENTRY_PHYSICAL_ENABLED,
                          "physical_writer_enabled": PHYSICAL_WRITER_ENABLED,
                          "GD12_boundary_sha256": GD12_BOUNDARY_SHA256,
                          "entry_validator_sha256": ENTRY_VALIDATOR_SHA256,
                          "fixed_GD13_output_exists": OUTPUT.exists(),
                          "fixed_GD13_entry_lock_exists": ENTRY_LOCK.exists(),
                          "scope": "read-only status; no port opened"}, indent=2))
        return
    if not ENTRY_PHYSICAL_ENABLED or not PHYSICAL_WRITER_ENABLED:
        parser.error("GD13 physical entry and writer remain disabled")
    if args.port is None or args.arm_token is None:
        parser.error("GD13 entry needs the exact token and port")
    result = enter_once(port=args.port, arm_token=args.arm_token, output=OUTPUT,
                        backend_factory=PhysicalStageBackend)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
