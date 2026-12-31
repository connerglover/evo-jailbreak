"""Disabled one-use read-only GD23 reconciliation adapter.

The interrupted writer claim is immutable. This adapter has a separate lock,
claim, and receipt. Both physical flags remain off pending independent review.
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
from preflight_resident_v6_usb import parse_directory
from plan_v7_gd19_dual_dispatch import physical_baselines, read_bundle, sha
from validate_gd12_recovery_parent import checked_transport_events
from validate_v7_gd19_probe_evidence import source_contract
import reconcile_gd23_ambiguous_candidate as ambiguous
import cleanup_gd23_ambiguous_gdnext_ram as cleanup
import run_gd11_recovery_candidate as original
import run_gd11_recovery_physical_candidate as recovery
import run_gd23_postreadback_candidate as guest
import run_resident_v7_usb as v7
import run_v7_after_gd12_offline as offline


STAGE = 23
PHYSICAL_ENTRY_ENABLED = True
PHYSICAL_READBACK_ENABLED = True
ARM_TOKEN = "GD23-RECONCILE-READONLY-66ecc8693175fcb8-f02c5cb805e21579-be783a8018baa8a6"
PHYSICAL_OUTPUT = original.BASE / "v7-data-after-gd12-2026-12-30-a/GD23-reconciliation"
PHYSICAL_LOCK = original.BASE / "GD23-reconciliation-one-use-lock.json"
ARM_MANIFEST = ROOT / "tools/gd23_reconciliation_arm.json"
GUEST_VALIDATOR = ROOT / "tools/validate_gd23_reconciliation_physical_entry_guest.py"
CLEANUP_BOUNDARY_SHA256 = "be783a8018baa8a61423dc914b4ca68a27d7c324dcd410b159119eadd14e5825"
CLEANUP_AFTER_DIRECTORY_SHA256 = "bbe27206caea2121e58bba6be1472b105342a4fd5cfa2309670865e84d874501"
CLEANUP_BEFORE_DIRECTORY_SHA256 = "5686156ecbf9177818dcf73e3baf8b3fad13972ba05bb86ad5397bae1683a684"
CLEANUP_INFO_SHA256 = "dace3081b8afb4cd5bfa7b31707443c8d694ebd40f8ec7ff3ca3298644e5a5f4"
CLEANUP_INTENT_SHA256 = "09fc800a47d7bfe3ffe7fc775681eefba13656251b3eb25689fab9e62468389c"


def normalized_adapter_sha256() -> str:
    source = Path(__file__).read_text(encoding="utf-8").replace("\r\n", "\n")
    source, count = re.subn(r'^ARM_TOKEN = "[^"\n]+"$',
                            'ARM_TOKEN = "<REVIEWED_TOKEN>"', source,
                            count=1, flags=re.MULTILINE)
    if count != 1:
        raise RuntimeError("GD23 reconciliation arm source line differs")
    return hashlib.sha256(source.encode("utf-8")).hexdigest()


def verify_arm_manifest() -> dict:
    arm = json.loads(ARM_MANIFEST.read_text(encoding="utf-8"))
    validator = hashlib.sha256(GUEST_VALIDATOR.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    adapter = hashlib.sha256(Path(__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    normalized = normalized_adapter_sha256()
    expected_token = ("GD23-RECONCILE-READONLY-" + normalized[:16] + "-" +
                      validator[:16] + "-" + CLEANUP_BOUNDARY_SHA256[:16])
    if (arm.get("kind") != "GD23_reconciliation_arm_v1" or
            arm.get("armed_adapter_sha256") != adapter or
            arm.get("normalized_adapter_sha256") != normalized or
            arm.get("guest_validator_sha256") != validator or
            arm.get("guest_flash_sha256") != guest.GUEST_SOURCE_SHA or
            sha(ambiguous.GUEST_SOURCE.read_bytes()) != guest.GUEST_SOURCE_SHA or
            arm.get("cleanup_boundary_sha256") != CLEANUP_BOUNDARY_SHA256 or
            arm.get("cleanup_intent_sha256") != CLEANUP_INTENT_SHA256 or
            arm.get("original_claim_sha256") != ambiguous.CLAIM_SHA or
            arm.get("arm_token") != ARM_TOKEN or ARM_TOKEN != expected_token):
        raise RuntimeError("GD23 reconciliation reviewed arming manifest differs")
    return arm


class PhysicalReadbackBackend(offline.StageBackend):
    def __init__(self, port: str, evidence: Path, package: dict):
        super().__init__(port, evidence, STAGE, package)

    def writer(self):
        raise RuntimeError("GD23 reconciliation has no writer")


class GuestReadbackBackend:
    """Exact-type disposable bridge to the post-GD23 guest flash."""

    def __init__(self, evidence: Path, baseline: dict[str, bytes],
                 *, fault: str | None = None):
        self.inner = guest.GuestReadbackBackend(evidence, ambiguous.GUEST_SOURCE,
                                                 baseline, fault=fault)
        self.baseline = baseline
        self.port = "GUEST-ONLY"

    def identity_sha256(self) -> str:
        return self.inner.identity_sha256()

    def ram_python_names(self) -> list[str]:
        return self.inner.ram_python_names()

    def backup_count(self) -> int:
        guest.checked_exports(self.inner, self.baseline)
        return 13

    def observe(self, name: str):
        return self.inner.observe(name)

    def cleanup(self, name: str) -> None:
        self.inner.cleanup(name)


def verify_physical_cleanup_receipt() -> dict:
    """Require the separate audited exact-name RAM cleanup before any claim."""
    output = cleanup.OUTPUT
    if (output != ROOT / ".build/usb-control/gd23-gdnext-ram-cleanup-2026-12-30-a" or
            sha((output / "boundary.json").read_bytes()) != CLEANUP_BOUNDARY_SHA256 or
            sha((output / "before-directory.txt").read_bytes()) !=
            CLEANUP_BEFORE_DIRECTORY_SHA256 or
            sha((output / "after-directory.txt").read_bytes()) !=
            CLEANUP_AFTER_DIRECTORY_SHA256 or
            sha((output / "before-info.txt").read_bytes()) != CLEANUP_INFO_SHA256 or
            sha((output / "after-info.txt").read_bytes()) != CLEANUP_INFO_SHA256 or
            sha(cleanup.INTENT.read_bytes()) != CLEANUP_INTENT_SHA256):
        raise RuntimeError("reviewed GD23 exact-name RAM cleanup receipt differs")
    receipt = json.loads((output / "boundary.json").read_text(encoding="utf-8"))
    before = parse_directory((output / "before-directory.txt").read_text(encoding="utf-8"))
    after = parse_directory((output / "after-directory.txt").read_text(encoding="utf-8"))
    if (receipt.get("kind") != "GD23_gdnext_ram_cleanup_receipt_v1" or
            receipt.get("removed") != "GDNEXT type=15 RAM" or
            receipt.get("physical_run") is not True or
            receipt.get("one_use_intent_sha256") != CLEANUP_INTENT_SHA256 or
            receipt.get("before_directory_sha256") != CLEANUP_BEFORE_DIRECTORY_SHA256 or
            receipt.get("after_directory_sha256") != CLEANUP_AFTER_DIRECTORY_SHA256 or
            receipt.get("original_evidence_sha256") != {
                "claim": ambiguous.CLAIM_SHA, "marker": ambiguous.MARKER_SHA,
                "lock": ambiguous.LOCK_SHA, "events": ambiguous.EVENTS_SHA} or
            [row for row in before if row[1] == 15 and row[3] == "RAM"] !=
            [cleanup.ENTRY] or
            after != tuple(row for row in before if row != cleanup.ENTRY) or
            sum(row[3] == "ARC" for row in after) != 13 or
            any(row[1] == 15 and row[3] == "RAM" for row in after) or
            v7.checked_identity((output / "after-info.txt").read_text(encoding="utf-8")) !=
            ambiguous.original.IDENTITY):
        raise RuntimeError("GD23 cleanup receipt or clean after-directory differs")
    return receipt


def static_preflight(*, testing_guest: bool = False) -> tuple[dict, dict]:
    verify_arm_manifest()
    if not testing_guest:
        verify_physical_cleanup_receipt()
    state = ambiguous.inspect_saved_ambiguity()
    if state["state"] != "AWAITING_READBACK":
        raise RuntimeError("original GD23 ambiguous state differs")
    manifest = read_bundle()
    contract = source_contract(STAGE, manifest)
    baseline = physical_baselines(manifest)
    if (sha(ambiguous.GUEST_SOURCE.read_bytes()) != guest.GUEST_SOURCE_SHA or
            guest.checked_guest_boundary(contract)["certificate_sha256"] !=
            guest.GUEST_BOUNDARY_SHA):
        raise RuntimeError("source-derived GD23 guest control differs")
    return contract, baseline


def run_injected(backend, *, output: Path, lock: Path,
                 testing_guest: bool, clock=time.time) -> dict:
    if not lock.is_file() or not (output / "claim.json").is_file():
        raise RuntimeError("reconciliation requires durable separate claim and lock")
    if testing_guest:
        if (type(backend) is not GuestReadbackBackend or backend.port != "GUEST-ONLY" or
                not output.resolve().is_relative_to((ROOT / ".build").resolve()) or
                output.resolve().is_relative_to(original.BASE.resolve())):
            raise RuntimeError("disposable reconciliation guest backend differs")
    elif (not PHYSICAL_ENTRY_ENABLED or not PHYSICAL_READBACK_ENABLED or
          type(backend) is not PhysicalReadbackBackend or backend.port != "COM4" or
          output != PHYSICAL_OUTPUT or lock != PHYSICAL_LOCK):
        raise RuntimeError("physical GD23 reconciliation remains disabled")
    contract, _ = static_preflight(testing_guest=testing_guest)
    evidence = output / "evidence"
    identity = json.loads((ambiguous.PHYSICAL_STAGE / "claim.json").read_text())[
        "device_identity_sha256"]
    if backend.identity_sha256() != identity or backend.ram_python_names():
        raise RuntimeError("GD23 reconciliation identity or Python RAM differs")
    if backend.backup_count() != 13:
        raise RuntimeError("GD23 reconciliation lacks 13 matching live exports")
    observations = []
    for name, expected, program in (("GDNEXT", 88, contract["status_sha256"]),
                                    ("GDBK23", 44, contract["block_probe_sha256"])):
        observed = backend.observe(name)
        offline._fresh(observed, name, expected, program, evidence,
                       now=clock(),
                       after=(0 if not observations else observations[-1].captured_at))
        if backend.ram_python_names() != [name]:
            raise RuntimeError("reconciliation probe RAM boundary differs")
        observations.append(observed)
        backend.cleanup(name)
        if backend.ram_python_names():
            raise RuntimeError("reconciliation cleanup left Python RAM")
    if backend.backup_count() != 13 or backend.identity_sha256() != identity:
        raise RuntimeError("reconciliation exports or identity changed")
    checked_transport_events(evidence / "events.jsonl", [asdict(x) for x in observations])
    claim = output / "claim.json"
    readback = evidence / "readback.json"
    recovery.create_once(readback, {"kind": "GD23_reconciliation_readback_v1",
                                    "source_claim_sha256": ambiguous.CLAIM_SHA,
                                    "source_events_sha256": ambiguous.EVENTS_SHA,
                                    "identity_sha256": identity,
                                    "archive_exports_before_after": 13,
                                    "status_observation": asdict(observations[0]),
                                    "block_observation": asdict(observations[1])})
    result = {"kind": "GD23_reconciliation_one_use_receipt_v1",
              "source_claim_sha256": ambiguous.CLAIM_SHA,
              "source_events_sha256": ambiguous.EVENTS_SHA,
              "lock_sha256": offline.digest(lock),
              "claim_sha256": offline.digest(claim),
              "readback_sha256": offline.digest(readback),
              "event_log_sha256": offline.digest(evidence / "events.jsonl"),
              "GDNEXT": 88, "GDBK23": 44, "archive_exports": 13,
              "physical_run": not testing_guest,
              "original_GD23_boundary_created": False}
    recovery.create_once(output / "receipt.json", result)
    return result


def enter_once(*, port: str, arm_token: str, output: Path, lock: Path,
               backend_factory, testing_guest: bool = False) -> dict:
    if testing_guest:
        if (port != "GUEST-NO-PORT" or output == PHYSICAL_OUTPUT or
                lock == PHYSICAL_LOCK or
                not output.resolve().is_relative_to((ROOT / ".build").resolve()) or
                output.resolve().is_relative_to(original.BASE.resolve())):
            raise RuntimeError("disposable reconciliation paths differ")
    elif (not PHYSICAL_ENTRY_ENABLED or not PHYSICAL_READBACK_ENABLED or
          port != "COM4" or arm_token != ARM_TOKEN or
          output != PHYSICAL_OUTPUT or lock != PHYSICAL_LOCK or
          backend_factory is not PhysicalReadbackBackend):
        raise RuntimeError("physical GD23 reconciliation remains disabled")
    contract, baseline = static_preflight(testing_guest=testing_guest)
    if output.exists() or lock.exists() or PHYSICAL_OUTPUT.exists() or PHYSICAL_LOCK.exists():
        raise RuntimeError("one-use reconciliation output or lock already exists")
    if not output.parent.is_dir() or not lock.parent.is_dir():
        raise RuntimeError("reconciliation output and lock parents must exist")
    recovery.create_once(lock, {"kind": "GD23_reconciliation_one_use_lock_v1",
                                "source_claim_sha256": ambiguous.CLAIM_SHA,
                                "testing_guest": testing_guest})
    output.mkdir(exist_ok=False)
    recovery.sync_directory(output.parent)
    evidence = output / "evidence"
    evidence.mkdir()
    recovery.sync_directory(output)
    recovery.create_once(output / "claim.json", {
        "kind": "GD23_reconciliation_one_use_claim_v1",
        "source_claim_sha256": ambiguous.CLAIM_SHA,
        "source_events_sha256": ambiguous.EVENTS_SHA,
        "lock_sha256": offline.digest(lock),
        "status_sha256": contract["status_sha256"],
        "block_probe_sha256": contract["block_probe_sha256"]})
    backend = (backend_factory(port, evidence, offline.artifacts(STAGE)) if not testing_guest
               else backend_factory(evidence, baseline))
    return run_injected(backend, output=output, lock=lock, testing_guest=testing_guest)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port")
    parser.add_argument("--arm-token")
    args = parser.parse_args(argv)
    if args.port is None and args.arm_token is None:
        verify_arm_manifest()
        state = ambiguous.inspect_saved_ambiguity()
        print(json.dumps({"physical_entry_enabled": PHYSICAL_ENTRY_ENABLED,
                          "physical_readback_enabled": PHYSICAL_READBACK_ENABLED,
                          "original_GD23_state": state["state"],
                          "reviewed_adapter_sha256": normalized_adapter_sha256(),
                          "cleanup_boundary_sha256": CLEANUP_BOUNDARY_SHA256,
                          "physical_output_exists": PHYSICAL_OUTPUT.exists(),
                          "physical_lock_exists": PHYSICAL_LOCK.exists(),
                          "scope": "status only; no port opened"}, indent=2))
        return
    if not PHYSICAL_ENTRY_ENABLED or not PHYSICAL_READBACK_ENABLED:
        parser.error("physical GD23 reconciliation remains disabled")
    if args.port != "COM4" or args.arm_token != ARM_TOKEN:
        parser.error("exact reviewed COM4 port and arm token required")
    result = enter_once(port=args.port, arm_token=args.arm_token,
                        output=PHYSICAL_OUTPUT, lock=PHYSICAL_LOCK,
                        backend_factory=PhysicalReadbackBackend)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
