"""Check 18 source contracts and a disposable GDBK20=44 guest readback."""

from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT
from plan_v7_gd19_dual_dispatch import GD19_PATH, physical_baselines, read_bundle, sha
from validate_v7_after_gd12_offline import GuestStageBackend
from validate_resident_v7_desktop_guest import PERSISTENT
from validate_v7_gd19_probe_evidence import (DATA_STAGES, boundary_receipt,
                                             independent_physical_pin,
                                             postreadback_receipt, source_contract)
import run_v7_after_gd12_offline as offline


GUEST_BOUNDARY = ROOT / ".build/gd20-entry-guest-gbsr8i3s/success/boundary.json"
GUEST_FLASH = ROOT / ".build/gd20-entry-guest-gbsr8i3s/success/evidence/working.flash"


def main() -> dict:
    manifest = read_bundle()
    baseline = physical_baselines(manifest)
    contracts = {index: source_contract(index, manifest) for index in DATA_STAGES}
    if len(contracts) != 18 or not GUEST_BOUNDARY.is_file() or not GUEST_FLASH.is_file():
        raise RuntimeError("18 source contracts or saved GD20 guest fixture missing")
    physical = GD19_PATH.parent / "GD20/boundary.json"
    physical_receipt = boundary_receipt(20, physical, contracts[20], baseline)
    pinned = independent_physical_pin(20, physical)
    if physical_receipt["certificate_sha256"] != pinned:
        raise RuntimeError("saved physical GD20 evidence pin differs")
    folder = Path(tempfile.mkdtemp(prefix="v7-gd19-readback-guest-", dir=ROOT / ".build"))
    evidence = folder / "evidence"
    evidence.mkdir()
    guest_before = GUEST_FLASH.read_bytes()
    backend = GuestStageBackend(evidence, 20, offline.artifacts(20), GUEST_FLASH)
    observation = backend.observe("GDBK20")
    if observation.value != 44 or backend.ram_python_names() != ["GDBK20"]:
        raise RuntimeError("source-derived guest postwrite GDBK did not read complete block")
    backend.cleanup("GDBK20")
    if backend.ram_python_names() or backend.flash.read_bytes()[PERSISTENT] != guest_before[PERSISTENT]:
        raise RuntimeError("guest readback changed persistent flash or left Python RAM")
    receipt_file = evidence / "postreadback.json"
    guest_certificate_sha = sha(GUEST_BOUNDARY.read_bytes())
    receipt_file.write_text(json.dumps({"stage": 20,
                                        "boundary_sha256": guest_certificate_sha,
                                        "observation": asdict(observation)}, indent=2) + "\n")
    # The saved guest writer fixture is older than this new diagnostic run.
    # Model a timely follow-up receipt; do not claim physical freshness.
    after = observation.captured_at - 1
    accepted = postreadback_receipt(20, receipt_file, contracts[20],
                                    boundary_sha256=guest_certificate_sha, after=after)
    if accepted["readback"] != 44:
        raise RuntimeError("guest readback receipt did not validate")
    try:
        postreadback_receipt(20, receipt_file, contracts[20],
                             boundary_sha256="0" * 64, after=after)
    except RuntimeError:
        pass
    else:
        raise RuntimeError("readback for a different certificate was accepted")
    screen = Path(observation.screen)
    original_screen = screen.read_bytes()
    screen.write_bytes(bytes([original_screen[0] ^ 1]) + original_screen[1:])
    try:
        postreadback_receipt(20, receipt_file, contracts[20],
                             boundary_sha256=guest_certificate_sha, after=after)
    except RuntimeError:
        pass
    else:
        raise RuntimeError("damaged postreadback screenshot was accepted")
    screen.write_bytes(original_screen)
    events = evidence / "events.jsonl"
    original_events = events.read_bytes()
    events.write_bytes(original_events + original_events.splitlines()[-1] + b"\n")
    try:
        postreadback_receipt(20, receipt_file, contracts[20],
                             boundary_sha256=guest_certificate_sha, after=after)
    except RuntimeError:
        pass
    else:
        raise RuntimeError("duplicated readback capture event was accepted")
    events.write_bytes(original_events)
    if postreadback_receipt(20, receipt_file, contracts[20],
                            boundary_sha256=guest_certificate_sha, after=after) != accepted:
        raise RuntimeError("restored readback receipt differs")
    result = {"source_derived_D_data_contracts": list(DATA_STAGES),
              "saved_physical_GD20_boundary_rechecked": pinned,
              "physical_GD20_explicit_postwrite_GDBK44": "missing",
              "guest_postwrite_GDBK20": 44,
              "guest_readback_changed_flash": False,
              "tampered_screenshot_refused": True,
              "wrong_boundary_binding_refused": True,
              "duplicated_transport_capture_refused": True,
              "scope": "saved physical evidence read-only plus disposable guest readback; no COM4",
              "evidence_dir": str(folder)}
    (folder / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    main()
