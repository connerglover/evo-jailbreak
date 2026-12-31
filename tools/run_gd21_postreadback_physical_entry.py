"""One-use GD21 read-only physical adapter, with both physical gates OFF.

Default invocation reports status without opening a port. A disposable guest
backend may exercise the exact protocol; COM4 is unreachable until separate
review arms both explicit flags and the one-use token.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import re
import time

from audit_launcher_registry import ROOT
from plan_v7_gd19_dual_dispatch import GD19_PATH, physical_baselines, read_bundle
from validate_gd12_recovery_parent import checked_transport_events
from validate_v7_gd19_probe_evidence import (boundary_receipt,
                                             independent_physical_pin,
                                             postreadback_receipt, source_contract)
import run_gd11_recovery_candidate as original
import run_gd11_recovery_physical_candidate as recovery
import run_v7_after_gd12_offline as offline


STAGE = 21
BOUNDARY = GD19_PATH.parent / "GD21/boundary.json"
BOUNDARY_SHA256 = "d6b3f683c51749fb77971de57488db3e901be785ef447c82a998fcf463fc5e85"
PHYSICAL_OUTPUT = GD19_PATH.parent / "GD21-postreadback"
PHYSICAL_LOCK = original.BASE / "GD21-postreadback-one-use-lock.json"
PHYSICAL_ENTRY_ENABLED = True
PHYSICAL_READBACK_ENABLED = True
ARM_TOKEN = "GD21-POSTREADBACK-ONE-USE-f0cc48d734f3726e-2ce4ebe53f9f3a5c-d6b3f683c51749fb"
PREARM_ADAPTER_SHA256 = "b35337ac8c633e4872d25ac058cbdacb79fe043f639c6935ad3be8bc72a7d7dd"
GUEST_VALIDATION_FLASH = ROOT / ".build/gd21-entry-guest-la1v7n8q/success/evidence/working.flash"
GUEST_VALIDATION_SHA256 = "2ce4ebe53f9f3a5ca60ef4a8d740ab6678c350cc327abc5a8e0cb1aff6a3248e"
ARM_MANIFEST = ROOT / "tools/gd21_postreadback_arm.json"


def normalized_adapter_sha256() -> str:
    source = Path(__file__).read_text(encoding="utf-8").replace("\r\n", "\n")
    source, count = re.subn(r'^ARM_TOKEN = "[^"\n]+"$',
                            'ARM_TOKEN = "<REVIEWED_TOKEN>"', source,
                            count=1, flags=re.MULTILINE)
    if count != 1:
        raise RuntimeError("GD21 readback arm token source line differs")
    return hashlib.sha256(source.encode("utf-8")).hexdigest()


def verify_arm_manifest() -> dict:
    arm = json.loads(ARM_MANIFEST.read_text(encoding="utf-8"))
    expected_token = ("GD21-POSTREADBACK-ONE-USE-" +
                      arm["normalized_adapter_sha256"][:16] + "-" +
                      GUEST_VALIDATION_SHA256[:16] + "-" +
                      BOUNDARY_SHA256[:16])
    if (arm.get("kind") != "GD21_postreadback_arm_v1" or
            arm.get("prearm_adapter_sha256") != PREARM_ADAPTER_SHA256 or
            arm.get("armed_adapter_sha256") != hashlib.sha256(
                Path(__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest() or
            arm.get("normalized_adapter_sha256") != normalized_adapter_sha256() or
            arm.get("guest_validation_flash_sha256") != GUEST_VALIDATION_SHA256 or
            arm.get("boundary_sha256") != BOUNDARY_SHA256 or
            arm.get("arm_token") != ARM_TOKEN or ARM_TOKEN != expected_token or
            hashlib.sha256(GUEST_VALIDATION_FLASH.read_bytes()).hexdigest() !=
            GUEST_VALIDATION_SHA256):
        raise RuntimeError("GD21 readback reviewed arm manifest or guest source differs")
    return arm


class PhysicalReadbackBackend(offline.StageBackend):
    """Existing USB adapter for identity, 13 exports, and screenshot events."""

    def __init__(self, port: str, evidence: Path, package: dict):
        super().__init__(port, evidence, STAGE, package)

    def writer(self):
        raise RuntimeError("GD21 postreadback has no writer")


def static_preflight() -> tuple[dict, dict, dict]:
    verify_arm_manifest()
    manifest = read_bundle()
    saved = physical_baselines(manifest)
    contract = source_contract(STAGE, manifest)
    observed = boundary_receipt(STAGE, BOUNDARY, contract, saved)
    if (observed["certificate_sha256"] != BOUNDARY_SHA256 or
            independent_physical_pin(STAGE, BOUNDARY) != BOUNDARY_SHA256):
        raise RuntimeError("audited GD21 certificate or independent pin differs")
    return contract, observed, saved


def run_injected(backend, *, output: Path, lock: Path, testing_guest: bool,
                 clock=time.time) -> dict:
    """Run the already-claimed read-only protocol; no writer method is used."""
    if not lock.is_file() or not (output / "claim.json").is_file():
        raise RuntimeError("readback needs durable one-use lock and claim")
    if testing_guest:
        if (getattr(backend, "port", None) != "GUEST-ONLY" or
                output.resolve().is_relative_to(original.BASE.resolve()) or
                not output.resolve().is_relative_to((ROOT / ".build").resolve())):
            raise RuntimeError("guest readback backend or output differs")
    elif (not PHYSICAL_ENTRY_ENABLED or not PHYSICAL_READBACK_ENABLED or
          type(backend) is not PhysicalReadbackBackend or backend.port != "COM4" or
          output != PHYSICAL_OUTPUT or lock != PHYSICAL_LOCK):
        raise RuntimeError("physical GD21 readback remains disabled")
    contract, physical, _ = static_preflight()
    evidence = output / "evidence"
    if (backend.identity_sha256() != json.loads(BOUNDARY.read_text())[
            "device_identity_sha256"] or backend.ram_python_names()):
        raise RuntimeError("GD21 readback identity or Python RAM differs")
    if backend.backup_count() != 13:
        raise RuntimeError("GD21 readback preflight lacks 13 live Archive exports")
    observations = []
    for name, expected, program in (("GDNEXT", 86, contract["status_sha256"]),
                                    ("GDBK21", 44, contract["block_probe_sha256"])):
        value = backend.observe(name)
        offline._fresh(value, name, expected, program, evidence, now=clock(),
                       after=(physical["post_status_at"] if not observations
                              else observations[-1].captured_at))
        if backend.ram_python_names() != [name]:
            raise RuntimeError("readback probe RAM name differs")
        observations.append(value)
        backend.cleanup(name)
        if backend.ram_python_names():
            raise RuntimeError("readback cleanup left Python RAM")
    if backend.backup_count() != 13 or backend.identity_sha256() != \
            json.loads(BOUNDARY.read_text())["device_identity_sha256"]:
        raise RuntimeError("GD21 readback postflight exports or identity differ")
    checked_transport_events(evidence / "events.jsonl", [asdict(x) for x in observations])
    claim = output / "claim.json"
    receipt_file = evidence / "postreadback.json"
    recovery.create_once(receipt_file, {"stage": STAGE,
                                       "boundary_sha256": BOUNDARY_SHA256,
                                       "identity_sha256": backend.identity_sha256(),
                                       "archive_exports_before_after": 13,
                                       "status_observation": asdict(observations[0]),
                                       "observation": asdict(observations[1])})
    checked = postreadback_receipt(STAGE, receipt_file, contract,
                                    boundary_sha256=BOUNDARY_SHA256,
                                    after=physical["post_status_at"], now=clock())
    result = {"kind": "GD21_postreadback_one_use_receipt_v1",
              "boundary_sha256": BOUNDARY_SHA256,
              "lock_sha256": offline.digest(lock),
              "claim_sha256": offline.digest(claim),
              "postreadback_sha256": offline.digest(receipt_file),
              "event_log_sha256": checked["event_log_sha256"],
              "GDNEXT": 86, "GDBK21": 44,
              "archive_exports": 13,
              "physical_run": not testing_guest}
    recovery.create_once(output / "receipt.json", result)
    return result


def enter_once(*, port: str, arm_token: str, output: Path, lock: Path,
               backend_factory, testing_guest: bool = False) -> dict:
    if testing_guest:
        if (port != "GUEST-NO-PORT" or output == PHYSICAL_OUTPUT or
                lock == PHYSICAL_LOCK or
                not output.resolve().is_relative_to((ROOT / ".build").resolve()) or
                output.resolve().is_relative_to(original.BASE.resolve())):
            raise RuntimeError("disposable guest readback path or port differs")
    elif (not PHYSICAL_ENTRY_ENABLED or not PHYSICAL_READBACK_ENABLED or
          port != "COM4" or arm_token != ARM_TOKEN or
          output != PHYSICAL_OUTPUT or lock != PHYSICAL_LOCK or
          backend_factory is not PhysicalReadbackBackend):
        raise RuntimeError("physical GD21 readback entry and probe remain disabled")
    static_preflight()
    if output.exists() or lock.exists() or PHYSICAL_OUTPUT.exists() or PHYSICAL_LOCK.exists():
        raise RuntimeError("one-use GD21 readback output or lock already exists")
    if not output.parent.is_dir() or not lock.parent.is_dir():
        raise RuntimeError("readback output/lock parents must already exist")
    recovery.create_once(lock, {"kind": "GD21_postreadback_one_use_lock_v1",
                                "boundary_sha256": BOUNDARY_SHA256,
                                "testing_guest": testing_guest})
    output.mkdir(exist_ok=False)
    recovery.sync_directory(output.parent)
    evidence = output / "evidence"
    evidence.mkdir()
    recovery.sync_directory(output)
    recovery.create_once(output / "claim.json", {
        "kind": "GD21_postreadback_one_use_claim_v1",
        "boundary_sha256": BOUNDARY_SHA256,
        "lock_sha256": offline.digest(lock),
        "status_sha256": original.GDNEXT_PROGRAM,
        "block_probe_sha256": source_contract(STAGE, read_bundle())["block_probe_sha256"]})
    backend = backend_factory(port, evidence, offline.artifacts(STAGE))
    return run_injected(backend, output=output, lock=lock,
                        testing_guest=testing_guest)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port")
    parser.add_argument("--arm-token")
    args = parser.parse_args(argv)
    if args.port is None and args.arm_token is None:
        verify_arm_manifest()
        print(json.dumps({"physical_entry_enabled": PHYSICAL_ENTRY_ENABLED,
                          "physical_readback_enabled": PHYSICAL_READBACK_ENABLED,
                          "boundary_sha256": BOUNDARY_SHA256,
                          "reviewed_adapter_sha256": normalized_adapter_sha256(),
                          "guest_validation_flash_sha256": GUEST_VALIDATION_SHA256,
                          "physical_output_exists": PHYSICAL_OUTPUT.exists(),
                          "physical_lock_exists": PHYSICAL_LOCK.exists(),
                          "scope": "status only; no port opened"}, indent=2))
        return
    if not PHYSICAL_ENTRY_ENABLED or not PHYSICAL_READBACK_ENABLED:
        parser.error("physical GD21 postreadback remains disabled")
    if args.port != "COM4" or args.arm_token != ARM_TOKEN:
        parser.error("exact reviewed COM4 port and arm token required")
    result = enter_once(port=args.port, arm_token=args.arm_token,
                        output=PHYSICAL_OUTPUT, lock=PHYSICAL_LOCK,
                        backend_factory=PhysicalReadbackBackend)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
