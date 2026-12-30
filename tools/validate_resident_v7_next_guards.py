"""Focused negative controls for emulator-only v7 data-stage trust gates."""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT
from validate_resident_v7_controller import IDENTITY
import run_resident_v7_next_guest as next_guest
import run_resident_v7_usb as v7


FIXTURE = ROOT / ".build/v7-next-guest-6el7e3xs"
STAGE1_JOURNAL = ROOT / ".build/v7-stage1-guest-vk7lkftm/guest/v7-stage1.jsonl"
STAGE1_HASH = "dc28eefde8a1616f35f15711721073c1fee3d9302e2b16e9b48697d1a0568cbd"
STAGE2_HASH = "bbfae4f8ff42d3725f1a04b7704803e87b609423064b568556cdd836ddc128f6"


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def expect_refusal(fn, fragment: str) -> None:
    try:
        fn()
    except RuntimeError as exc:
        if fragment not in str(exc):
            raise AssertionError(f"expected {fragment!r}, got {exc!r}") from exc
    else:
        raise AssertionError(f"expected refusal containing {fragment!r}")


def controller(index: int, parent: Path, parent_hash: str,
               metadata: dict, probe: dict, output: Path) -> next_guest.BlockController:
    return next_guest.BlockController(index, None,
        v7.Journal(output / "child.jsonl"), v7.Journal(parent), parent_hash,
        metadata, probe, identity=IDENTITY)


def clone_parent(source: Path, output: Path, *, edit=None,
                 wrong_result_screen: bool = False) -> tuple[Path, str]:
    output.mkdir()
    rows = copy.deepcopy(v7.Journal(source).events())
    if edit:
        edit(rows)
    parent = v7.Journal(output / "parent.jsonl")
    postflight = next(row for row in rows
                      if row.get("event") == "stage_one_postflight_observed")
    for row in rows:
        screenshot = row.get("screenshot")
        if screenshot:
            prior = Path(postflight["screenshot"] if
                         wrong_result_screen and row["event"] ==
                         "stage_one_writer_result" else screenshot)
            replacement = output / Path(screenshot).name
            shutil.copyfile(prior, replacement)
            row["screenshot"] = str(replacement)
            row["sha256"] = digest(replacement.read_bytes())
        event = row.pop("event")
        for key in ("hash", "seq", "prev"):
            row.pop(key, None)
        parent.record(event, **row)
    return parent.path, parent.events()[-1]["hash"]


def main() -> None:
    metadata = v7.package()
    p2 = json.loads((FIXTURE / "probe2/manifest.json").read_text())
    p3 = json.loads((FIXTURE / "probe3/manifest.json").read_text())
    output = Path(tempfile.mkdtemp(prefix="v7-next-guards-", dir=ROOT / ".build"))
    controller(2, STAGE1_JOURNAL, STAGE1_HASH, metadata, p2,
               output / "valid2").require_parent()
    controller(3, FIXTURE / "GD02/GD02.jsonl", STAGE2_HASH, metadata, p3,
               output / "valid3").require_parent()
    cases = {
        "wrong-package": lambda rows: rows[0].__setitem__("package_sha256", "0" * 64),
        "wrong-device": lambda rows: rows[0].__setitem__("device_identity_sha256", "0" * 64),
        "wrong-writer": lambda rows: next(r for r in rows if r["event"] ==
            "stage_one_writer_started").__setitem__("program_sha256", "0" * 64),
        "wrong-result": lambda rows: next(r for r in rows if r["event"] ==
            "stage_one_writer_result").__setitem__("result", "NATIVE 91"),
        "missing-writer": lambda rows: rows.remove(next(r for r in rows if r["event"] ==
            "stage_one_writer_started")),
        "missing-result": lambda rows: rows.remove(next(r for r in rows if r["event"] ==
            "stage_one_writer_result")),
    }
    results = {}
    for name, edit in cases.items():
        case = output / name
        parent, claim = clone_parent(STAGE1_JOURNAL, case, edit=edit)
        trial = controller(2, parent, claim, metadata, p2, case)
        expected = ("package or device differs" if name in
                    ("wrong-package", "wrong-device") else
                    "boundary does not lead to this stage")
        expect_refusal(trial.require_parent, expected)
        results[name] = True
    case = output / "wrong-result-image"
    parent, claim = clone_parent(STAGE1_JOURNAL, case, wrong_result_screen=True)
    trial = controller(2, parent, claim, metadata, p2, case)
    expect_refusal(trial.require_parent, "did not display NATIVE 42")
    results["wrong-result-image"] = True

    for name, change in (
        ("wrong-target-vma", {"target_vma": "0x00000000"}),
        ("wrong-prefix", {"prefix_sha256": "0" * 64}),
    ):
        case = output / name
        altered = {**p2, **change}
        expect_refusal(lambda: controller(2, STAGE1_JOURNAL, STAGE1_HASH,
                                          metadata, altered, case),
                       "source-generated block probe differs" if name ==
                       "wrong-target-vma" else
                       "independently regenerated v7 bytes")
        results[name] = True
    forged_dir = output / "forged-program"
    forged_dir.mkdir()
    forged = forged_dir / "GDBK02.py"
    forged.write_bytes(Path(p2["program"]).read_bytes() + b"# altered\n")
    changed = {**p2, "program": str(forged),
               "program_sha256": digest(forged.read_bytes())}
    expect_refusal(lambda: controller(2, STAGE1_JOURNAL, STAGE1_HASH,
                                      metadata, changed, forged_dir),
                   "independently regenerated v7 bytes")
    results["forged-program-and-matching-hash"] = True
    summary = {"valid_GD02_and_GD03_parents": True,
               "internally_rehashed_negative_controls": results,
               "physical_usb_used": False, "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
