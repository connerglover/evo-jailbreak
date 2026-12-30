"""Disabled physical grouped GD11+ candidate, exercised on disposable guest.

No CLI option opens COM4 or starts a physical writer. The concrete adapter is
kept separate from the earlier guest-only batch prototype for review.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

from PIL import Image

from audit_launcher_registry import ROOT
from build_resident_v7_block_probe import build as build_probe
from preflight_resident_v6_usb import parse_directory
from resident_block_ocr import decode_block
from resident_status_ocr import decode as decode_status
from run_resident_v7_guest_batch import BatchGuest, visible_snapshot
from validate_resident_v7_controller import IDENTITY
from validate_resident_v7_desktop_guest import PERSISTENT, SIGNED
import run_resident_v7_multiblock_usb as multi
import run_resident_v7_gd08_usb as gd08
import run_resident_v7_gd09_usb as gd09
import run_resident_v7_gd10_usb as gd10
import run_resident_v7_next_guest as continuation
import run_resident_v7_usb as v7


PHYSICAL_GROUP_WRITER_ENABLED = False
PHYSICAL_GD08_HASH = "902a6c1896e45192447a05dbd1561392d67dc70e2c0638da43060d2e3417e03d"
PHYSICAL_GD08_FILE_SHA256 = "dcd8cb8997f2a7492beb653037cb43b3c28fd4bba0ababd8bc0b6c3e013a6d2f"
PHYSICAL_GD08_INTENT_SHA256 = "5f56513acbdfedb5ed8366fec6f87c2e71a62f89f4e5e6711595df1e935c491d"
PHYSICAL_BATCH_CLAIM = v7.PHYSICAL_PROBE_DIR / "v7-grouped-after-GD10-once.json"
PHYSICAL_GD08_SCREENS = {
    "block_preflight_ok": "bdd253cd252365ccfd2fe04d63718c65cd4ef5c4eb72e555398032ce535b4f44",
    "block_safety_observed": "122eec3736b686cfe5e2c68970eef4825ecd00b416ea5fa59c246b6b2be71445",
    "block_writer_result": "25d752a694419ffb403132c54fbe1fa1e259df3621ed9381ce48832ea24472ec",
    "block_postflight_observed": "1e2f556634b75505414c761f7f40a02dc68ec57c23fcfea3048d17ef22a6b3f3",
}
PHYSICAL_GD09_HASH = "6fe5d57e9b7fb565d78eb8dcd5fd5ea4ffbd3c19b043ccacbba299e2c88c85a9"
PHYSICAL_GD09_FILE_SHA256 = "5e4b427ae737e8fc7ec08179ff8df4bdceab802de2fd15c72a97be9b31ea5bcb"
PHYSICAL_GD09_INTENT_SHA256 = "d020c74066879b57ed574a9d1bcdcc15a10b037652a1e9bb510cff832ba09112"
PHYSICAL_GD09_SCREENS = {
    "block_preflight_ok": "d359744a318e37dce7bb5b16f7d4ad99868f5c3008da33ae9d33b418e9356d46",
    "block_safety_observed": "0f4e6c6106121102053b268cec1c7414911ac43be7f0f9ea4194c3251f4f48b1",
    "block_writer_result": "adbdb073a21128a2c3943e07a75b953558316cf43938ca9fc045bfaf5d26749c",
    "block_postflight_observed": "c942c5192c5ab3772a6babaf8dc60648016c9b8d6df407095e1710f937229632",
}
PHYSICAL_GD10_HASH = "9fc0e45e76f3c465748ed2a638d2c8916133a9e222049edbba07dfc38bee8b11"
PHYSICAL_GD10_FILE_SHA256 = "61233899dbb5b3dd7a1f6ee100810bda9c3134d6676e740d3ceaaf5f96a4a87a"
PHYSICAL_GD10_INTENT_SHA256 = "00c56ad91ec4f4f2c250728bc26548ca0cc36a985d272dc9904523b86a7361d1"
PHYSICAL_GD10_SCREENS = {
    "block_preflight_ok": "020f8dd3f6d1d95e7323188fd1d925a724818d6666c6e96225194c229ece52ba",
    "block_safety_observed": "d9285c26725009396c0f948d2f521f437ba47de73815ed86d25dc0d2c50638cb",
    "block_writer_result": "82131f522ae6288775f8469a3ab8b312826403b74fe4aae1161db47b153410ef",
    "block_postflight_observed": "2a4062c43894fc8a206aca432ff8ad02e2df718cc432c01e009713a6b179015a",
}
GUEST_SOURCE = ROOT / ".build/v7-multiblock-guest-gd07-gd08/GD07/working.flash"
GUEST_SOURCE_SHA256 = "bebb1ff3d4afb72c1768c31d22cebf897f950a90c9d3986b0424e42cac2dcb0a"
GUEST_PARENT = ROOT / ".build/v7-multiblock-guest-gd07-gd08/GD07/GD07.jsonl"
GUEST_PARENT_HASH = "c14baca610e5a84e0e46e96aa609ce51561f7e105d715dc9e9abf1f661bfa5cc"
GUEST_SOURCE_09 = ROOT / ".build/v7-multiblock-guest-gd07-gd08/GD08/working.flash"
GUEST_SOURCE_09_SHA256 = "262bcb028ce87d65207171c10d039446e9015d987e794f305a6407ee67bf244a"
GUEST_PARENT_09 = ROOT / ".build/v7-multiblock-guest-gd07-gd08/GD08/GD08.jsonl"
GUEST_PARENT_09_HASH = "7ce5260d6861d08e54b3150ce58eb470fcafda20b0d14d7a4350892a76bc4499"
GUEST_SOURCE_10 = ROOT / ".build/v7-grouped-physical-candidate-gd08-gd09/GD09/working.flash"
GUEST_SOURCE_10_SHA256 = "1a40406d687071190d644fe40aced4545f92ed6c51c4bc282d8744721d01bae5"
GUEST_PARENT_10 = ROOT / ".build/v7-grouped-physical-candidate-gd08-gd09/GD09/GD09.jsonl"
GUEST_PARENT_10_HASH = "a696afb545a9aacae9b59ab4b189c42ec89becb4dcaaf472cd63764e54b96ba5"


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def claim_parent_once(marker: Path, output: Path, indices: list[int]) -> str:
    """Durable parent claim survives even if a later batch directory is lost."""
    payload = {"physical_parent_hash": PHYSICAL_GD10_HASH,
               "package_sha256": v7.ZIP_SHA256,
               "device_identity_sha256": v7.DEVICE_IDENTITY_SHA256,
               "output": str(output.resolve()), "indices": indices}
    raw = (json.dumps(payload, sort_keys=True) + "\n").encode()
    try:
        fd = os.open(marker, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError as exc:
        raise RuntimeError("grouped parent claim exists; inspect prior batch before retry") from exc
    with os.fdopen(fd, "wb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    return digest(raw)


def reviewed_physical_gd08_parent(metadata: dict) -> v7.Journal:
    """Verify the audited GD08 record and screenshots without USB access."""
    multi.reviewed_physical_gd07_parent(metadata)
    if gd08.pinned_probe()["program_sha256"] != gd08.PROBE_SHA256:
        raise RuntimeError("reviewed physical GD08 probe differs")
    directory = v7.PHYSICAL_PROBE_DIR
    path = directory / "v7-GD08.jsonl"
    intent = directory / "GD08-writer-intent.json"
    rows = v7.Journal(path).events()
    events = ("session_bound", "block_parent_bound", "block_preflight_ok",
              "block_safety_observed", "block_backup_checked", "block_writer_started",
              "block_writer_result", "block_postflight_observed",
              "block_backup_checked", "block_boundary_ok")
    if (digest(path.read_bytes()) != PHYSICAL_GD08_FILE_SHA256 or
            digest(intent.read_bytes()) != PHYSICAL_GD08_INTENT_SHA256 or
            len(rows) != len(events) or tuple(r.get("event") for r in rows) != events or
            rows[0].get("package_sha256") != v7.ZIP_SHA256 or
            rows[0].get("device_identity_sha256") != v7.DEVICE_IDENTITY_SHA256 or
            rows[-1].get("hash") != PHYSICAL_GD08_HASH or
            rows[1].get("parent_hash") != multi.PHYSICAL_GD07_HASH or
            rows[1].get("stage") != 8 or rows[2].get("status") != 72 or
            rows[3].get("status") != 42 or
            rows[3].get("probe_sha256") != gd08.PROBE_SHA256 or
            rows[5].get("index") != 8 or
            rows[5].get("program_sha256") != metadata["by_index"][8]["program_sha256"] or
            rows[6].get("result") != "NATIVE 42" or
            rows[7].get("status") != 73 or
            rows[9].get("index") != 8 or rows[9].get("gdnext") != 73 or
            [(rows[i].get("phase"), rows[i].get("count")) for i in (4, 8)] !=
            [("write", 13), ("postflight", 13)]):
        raise RuntimeError("audited physical GD08 journal or intent differs")
    expected_intent = {"stage": 8, "parent_hash": multi.PHYSICAL_GD07_HASH,
                       "package_sha256": v7.ZIP_SHA256,
                       "program_sha256": metadata["by_index"][8]["program_sha256"],
                       "identity_sha256": v7.DEVICE_IDENTITY_SHA256}
    if json.loads(intent.read_text()) != expected_intent:
        raise RuntimeError("audited physical GD08 intent payload differs")
    for row in rows:
        expected = PHYSICAL_GD08_SCREENS.get(row["event"])
        if expected is None:
            continue
        screen = Path(row.get("screenshot", ""))
        if (not screen.is_file() or screen.resolve().parent != directory.resolve() or
                row.get("sha256") != expected or digest(screen.read_bytes()) != expected):
            raise RuntimeError("audited physical GD08 screenshot differs")
    if (decode_status(Path(rows[2]["screenshot"])) != 72 or
            decode_block(Path(rows[3]["screenshot"])) != 42 or
            decode_status(Path(rows[7]["screenshot"])) != 73):
        raise RuntimeError("audited physical GD08 status or target differs")
    with Image.open(Path(rows[6]["screenshot"])) as actual, \
            Image.open(v7.NATIVE42_REFERENCE) as reference:
        if v7.text_mask(actual.convert("RGB"), (0, 100, 120, 112)) != \
                v7.text_mask(reference.convert("RGB"), (0, 100, 120, 112)):
            raise RuntimeError("audited physical GD08 writer result differs")
    return v7.Journal(path)


def reviewed_physical_gd09_parent(metadata: dict) -> v7.Journal:
    """Verify the audited GD09 boundary without opening USB."""
    reviewed_physical_gd08_parent(metadata)
    if gd09.pinned_probe()["program_sha256"] != gd09.PROBE_SHA256:
        raise RuntimeError("reviewed physical GD09 probe differs")
    directory = v7.PHYSICAL_PROBE_DIR
    path = directory / "v7-GD09.jsonl"
    intent = directory / "GD09-writer-intent.json"
    rows = v7.Journal(path).events()
    events = ("session_bound", "block_parent_bound", "block_preflight_ok",
              "block_safety_observed", "block_backup_checked", "block_writer_started",
              "block_writer_result", "block_postflight_observed",
              "block_backup_checked", "block_boundary_ok")
    if (digest(path.read_bytes()) != PHYSICAL_GD09_FILE_SHA256 or
            digest(intent.read_bytes()) != PHYSICAL_GD09_INTENT_SHA256 or
            len(rows) != len(events) or tuple(r.get("event") for r in rows) != events or
            rows[0].get("package_sha256") != v7.ZIP_SHA256 or
            rows[0].get("device_identity_sha256") != v7.DEVICE_IDENTITY_SHA256 or
            rows[-1].get("hash") != PHYSICAL_GD09_HASH or
            rows[1].get("parent_hash") != PHYSICAL_GD08_HASH or
            rows[1].get("stage") != 9 or rows[2].get("status") != 73 or
            rows[3].get("status") != 42 or
            rows[3].get("probe_sha256") != gd09.PROBE_SHA256 or
            rows[5].get("index") != 9 or
            rows[5].get("program_sha256") != metadata["by_index"][9]["program_sha256"] or
            rows[6].get("result") != "NATIVE 42" or
            rows[7].get("status") != 74 or
            rows[9].get("index") != 9 or rows[9].get("gdnext") != 74 or
            [(rows[i].get("phase"), rows[i].get("count")) for i in (4, 8)] !=
            [("write", 13), ("postflight", 13)]):
        raise RuntimeError("audited physical GD09 journal or intent differs")
    expected_intent = {"stage": 9, "parent_hash": PHYSICAL_GD08_HASH,
                       "package_sha256": v7.ZIP_SHA256,
                       "program_sha256": metadata["by_index"][9]["program_sha256"],
                       "identity_sha256": v7.DEVICE_IDENTITY_SHA256}
    if json.loads(intent.read_text()) != expected_intent:
        raise RuntimeError("audited physical GD09 intent payload differs")
    for row in rows:
        expected = PHYSICAL_GD09_SCREENS.get(row["event"])
        if expected is None:
            continue
        screen = Path(row.get("screenshot", ""))
        if (not screen.is_file() or screen.resolve().parent != directory.resolve() or
                row.get("sha256") != expected or digest(screen.read_bytes()) != expected):
            raise RuntimeError("audited physical GD09 screenshot differs")
    if (decode_status(Path(rows[2]["screenshot"])) != 73 or
            decode_block(Path(rows[3]["screenshot"])) != 42 or
            decode_status(Path(rows[7]["screenshot"])) != 74):
        raise RuntimeError("audited physical GD09 status or target differs")
    with Image.open(Path(rows[6]["screenshot"])) as actual, \
            Image.open(v7.NATIVE42_REFERENCE) as reference:
        if v7.text_mask(actual.convert("RGB"), (0, 100, 120, 112)) != \
                v7.text_mask(reference.convert("RGB"), (0, 100, 120, 112)):
            raise RuntimeError("audited physical GD09 writer result differs")
    return v7.Journal(path)


def reviewed_physical_gd10_parent(metadata: dict) -> v7.Journal:
    """Verify the audited GD10 boundary without opening USB."""
    reviewed_physical_gd09_parent(metadata)
    if gd10.pinned_probe()["program_sha256"] != gd10.PROBE_SHA256:
        raise RuntimeError("reviewed physical GD10 probe differs")
    directory = v7.PHYSICAL_PROBE_DIR
    path = directory / "v7-GD10.jsonl"
    intent = directory / "GD10-writer-intent.json"
    rows = v7.Journal(path).events()
    events = ("session_bound", "block_parent_bound", "block_preflight_ok",
              "block_safety_observed", "block_backup_checked", "block_writer_started",
              "block_writer_result", "block_postflight_observed",
              "block_backup_checked", "block_boundary_ok")
    if (digest(path.read_bytes()) != PHYSICAL_GD10_FILE_SHA256 or
            digest(intent.read_bytes()) != PHYSICAL_GD10_INTENT_SHA256 or
            len(rows) != len(events) or tuple(r.get("event") for r in rows) != events or
            rows[0].get("package_sha256") != v7.ZIP_SHA256 or
            rows[0].get("device_identity_sha256") != v7.DEVICE_IDENTITY_SHA256 or
            rows[-1].get("hash") != PHYSICAL_GD10_HASH or
            rows[1].get("parent_hash") != PHYSICAL_GD09_HASH or
            rows[1].get("stage") != 10 or rows[2].get("status") != 74 or
            rows[3].get("status") != 42 or
            rows[3].get("probe_sha256") != gd10.PROBE_SHA256 or
            rows[5].get("index") != 10 or
            rows[5].get("program_sha256") != metadata["by_index"][10]["program_sha256"] or
            rows[6].get("result") != "NATIVE 42" or
            rows[7].get("status") != 75 or
            rows[9].get("index") != 10 or rows[9].get("gdnext") != 75 or
            [(rows[i].get("phase"), rows[i].get("count")) for i in (4, 8)] !=
            [("write", 13), ("postflight", 13)]):
        raise RuntimeError("audited physical GD10 journal or intent differs")
    expected_intent = {"stage": 10, "parent_hash": PHYSICAL_GD09_HASH,
                       "package_sha256": v7.ZIP_SHA256,
                       "program_sha256": metadata["by_index"][10]["program_sha256"],
                       "identity_sha256": v7.DEVICE_IDENTITY_SHA256}
    if json.loads(intent.read_text()) != expected_intent:
        raise RuntimeError("audited physical GD10 intent payload differs")
    for row in rows:
        expected = PHYSICAL_GD10_SCREENS.get(row["event"])
        if expected is None:
            continue
        screen = Path(row.get("screenshot", ""))
        if (not screen.is_file() or screen.resolve().parent != directory.resolve() or
                row.get("sha256") != expected or digest(screen.read_bytes()) != expected):
            raise RuntimeError("audited physical GD10 screenshot differs")
    if (decode_status(Path(rows[2]["screenshot"])) != 74 or
            decode_block(Path(rows[3]["screenshot"])) != 42 or
            decode_status(Path(rows[7]["screenshot"])) != 75):
        raise RuntimeError("audited physical GD10 status or target differs")
    with Image.open(Path(rows[6]["screenshot"])) as actual, \
            Image.open(v7.NATIVE42_REFERENCE) as reference:
        if v7.text_mask(actual.convert("RGB"), (0, 100, 120, 112)) != \
                v7.text_mask(reference.convert("RGB"), (0, 100, 120, 112)):
            raise RuntimeError("audited physical GD10 writer result differs")
    return v7.Journal(path)


class PhysicalDataDesktop(v7.DesktopUsb):
    """Concrete phase adapter. Physical writer dispatch remains hard-disabled."""

    read_only_get_file_timeout_seconds = 90

    def status_no_cleanup(self, index: int, phase: str):
        if index not in self.indices or phase not in ("preflight", "postflight"):
            raise RuntimeError("grouped status is outside the reviewed plan")
        screen = self.run_program(v7.PACKAGE / "GDNEXT.py", "GDNEXT",
                                  f"v7-group-GD{index:02d}-{phase}")
        return decode_status(screen), screen

    def block_no_cleanup(self, index: int, program: Path):
        probe = self.probes.get(index)
        if (index not in self.indices or probe is None or
                program.resolve() != Path(probe["program"]).resolve() or
                digest(program.read_bytes()) != probe["program_sha256"]):
            raise RuntimeError("grouped independent block probe differs")
        screen = self.run_program(program, f"GDBK{index:02d}",
                                  f"v7-group-GD{index:02d}-safety")
        return decode_block(screen), screen

    def stage_no_cleanup(self, index: int, program: Path):
        if self.port != "GUEST-ONLY" and not PHYSICAL_GROUP_WRITER_ENABLED:
            raise RuntimeError("physical grouped writer is disabled")
        item = self.metadata["by_index"].get(index)
        if (index not in self.indices or item is None or
                program.resolve() != v7.checked_path(v7.PACKAGE, item["program"],
                    r"stage-\d\d-data\.py").resolve() or
                digest(program.read_bytes()) != item["program_sha256"]):
            raise RuntimeError("grouped writer differs from the v7 package")
        screen = self.run_program(program, f"GD{index:02d}",
                                  f"v7-group-GD{index:02d}-writer")
        self.native42(screen)
        return "NATIVE 42", screen


class GuestDataDesktop(PhysicalDataDesktop, BatchGuest):
    """Real disposable guest USB/key bridge with 13-export checks."""


def exact_directory_cleanup(backend, name: str, before: tuple,
                            batch: v7.Journal, index: int, phase: str) -> None:
    """Require the entire directory to gain only the expected RAM script."""
    during = parse_directory(backend.call("--list-files"))
    added = set(during) - set(before)
    if (len(added) != 1 or len(during) != len(before) + 1 or
            next(iter(added))[0] != name or next(iter(added))[1] != 15 or
            next(iter(added))[3] != "RAM" or backend.ram_python_names() != [name]):
        raise RuntimeError(f"GD{index:02d} {phase} changed more than the expected RAM program")
    batch.record("exact_cleanup_started", stage=index, phase=phase, name=name,
                 baseline_sha256=digest(json.dumps(before).encode()))
    backend.cleanup(name)
    after = parse_directory(backend.call("--list-files"))
    if after != before or backend.ram_python_names():
        raise RuntimeError(f"GD{index:02d} {phase} did not restore the full directory")
    batch.record("exact_cleanup_done", stage=index, phase=phase, name=name,
                 directory_sha256=digest(json.dumps(after).encode()))


def phase(backend, runner: continuation.BlockController, batch: v7.Journal,
          index: int, label: str, name: str) -> dict:
    if backend.ram_python_names():
        raise RuntimeError("grouped phase requires empty RAM Python directory")
    before = parse_directory(backend.call("--list-files"))
    batch.record("phase_started", stage=index, phase=label,
                 directory_sha256=digest(json.dumps(before).encode()))
    outcome = runner.phase(label)
    exact_directory_cleanup(backend, name, before, batch, index, label)
    return outcome


def execute_block(backend, runner: continuation.BlockController,
                  batch: v7.Journal, index: int) -> tuple[dict, str]:
    """Shared physical/guest guarded phases and stop-on-ambiguity boundary."""
    try:
        phase(backend, runner, batch, index, "preflight", "GDNEXT")
        phase(backend, runner, batch, index, "safety", f"GDBK{index:02d}")
        phase(backend, runner, batch, index, "write", f"GD{index:02d}")
        boundary = phase(backend, runner, batch, index, "postflight", "GDNEXT")
        return boundary, multi.checked_intent(runner)
    except Exception as exc:
        batch.record("block_halted", stage=index, error=str(exc),
                     writer_intent_exists=runner.intent.exists())
        raise


def run_physical_candidate(port: str, output: Path, through: int = 12) -> dict:
    """Reviewable concrete path; hard-disabled until a separate approval patch."""
    if not PHYSICAL_GROUP_WRITER_ENABLED:
        raise RuntimeError("physical grouped writer remains disabled before USB")
    if port != "COM4":
        raise RuntimeError("grouped physical candidate needs the reviewed COM4 port")
    allowed = (ROOT / ".build/usb-control").resolve()
    target = output.resolve()
    if (not target.is_relative_to(allowed) or target == allowed or
            output.exists()):
        raise RuntimeError("grouped physical batch needs a new usb-control directory")
    metadata = v7.package()
    indices = multi.data_indices(metadata, 11, through)
    if through > 12:
        raise RuntimeError("physical grouped candidate is limited to GD11 and GD12")
    parent = reviewed_physical_gd10_parent(metadata)
    parent_hash = PHYSICAL_GD10_HASH
    claim_sha256 = claim_parent_once(PHYSICAL_BATCH_CLAIM, output, indices)
    output.mkdir(parents=True)
    batch = v7.Journal(output / "grouped.jsonl")
    with v7.stage_lock(output):
        batch.bind(v7.DEVICE_IDENTITY_SHA256)
        batch.record("grouped_plan", physical_parent_hash=parent_hash,
                     indices=indices, max_blocks=2, full_backup_passes_per_block=2,
                     parent_claim_sha256=claim_sha256)
        results = []
        previous_runner = None
        for index in indices:
            if digest(PHYSICAL_BATCH_CLAIM.read_bytes()) != claim_sha256:
                raise RuntimeError("grouped parent claim changed during batch")
            if previous_runner is not None:
                multi.checked_intent(previous_runner)
            stage_dir = output / f"GD{index:02d}"
            stage_dir.mkdir()
            probe = build_probe(index, output / f"probe-GD{index:02d}")
            backend = PhysicalDataDesktop(port, stage_dir)
            backend.indices, backend.probes, backend.metadata = tuple(indices), {index: probe}, metadata
            runner = continuation.BlockController(index, backend,
                v7.Journal(stage_dir / f"GD{index:02d}.jsonl"), parent, parent_hash,
                metadata, probe, identity=v7.DEVICE_IDENTITY_SHA256)
            batch.record("block_started", stage=index, parent_hash=parent_hash,
                         probe_sha256=probe["program_sha256"])
            boundary, intent_sha256 = execute_block(backend, runner, batch, index)
            if digest(PHYSICAL_BATCH_CLAIM.read_bytes()) != claim_sha256:
                raise RuntimeError("grouped parent claim changed after block")
            parent, parent_hash = runner.journal, runner.journal.events()[-1]["hash"]
            batch.record("block_complete", stage=index, boundary_hash=parent_hash,
                         gdnext=boundary["GDNEXT"], intent_sha256=intent_sha256,
                         verified_exports=13)
            results.append({"stage": index, "GDNEXT": boundary["GDNEXT"],
                            "journal_hash": parent_hash, "intent_sha256": intent_sha256})
            previous_runner = runner
        batch.record("batch_complete", stages=indices, final_hash=parent_hash)
    return {"scope": "physical grouped candidate", "blocks": results,
            "batch_hash": batch.events()[-1]["hash"], "journal_dir": str(output)}


def run_guest(output: Path, through: int = 10, *, first: int = 10,
              backend_type=GuestDataDesktop) -> dict:
    """Two-block guest proof. A failed batch is never resumed or replayed."""
    if not issubclass(backend_type, GuestDataDesktop):
        raise RuntimeError("grouped guest run needs a disposable guest adapter")
    metadata = v7.package()
    reviewed_physical_gd10_parent(metadata)
    indices = multi.data_indices(metadata, first, through)
    if first not in (8, 9, 10) or through > first + 1 or output.exists():
        raise RuntimeError("grouped guest run needs a new directory and two data blocks")
    sources = {
        8: (GUEST_SOURCE, GUEST_SOURCE_SHA256, GUEST_PARENT, GUEST_PARENT_HASH),
        9: (GUEST_SOURCE_09, GUEST_SOURCE_09_SHA256, GUEST_PARENT_09, GUEST_PARENT_09_HASH),
        10: (GUEST_SOURCE_10, GUEST_SOURCE_10_SHA256, GUEST_PARENT_10, GUEST_PARENT_10_HASH),
    }
    source_path, source_hash, parent_path, parent_hash = sources[first]
    source = source_path.read_bytes()
    if digest(source) != source_hash:
        raise RuntimeError("pinned guest flash differs")
    parent = v7.Journal(parent_path)
    if parent.events()[-1]["hash"] != parent_hash:
        raise RuntimeError("pinned guest boundary differs")
    visible = visible_snapshot(source)
    output.mkdir(parents=True)
    batch = v7.Journal(output / "grouped.jsonl")
    batch.bind(IDENTITY)
    batch.record("grouped_plan", physical_parent_hash=PHYSICAL_GD10_HASH,
                 guest_parent_hash=parent_hash, indices=indices,
                 source_sha256=source_hash, physical_writer_enabled=False)
    source_dir = output / "source"
    source_dir.mkdir()
    source_backend = BatchGuest(source_dir, source_path, visible)
    baseline = source_backend.export_visible_13(source_dir / "exports")
    batch.record("source_exports_checked", count=len(baseline))
    flash = source_path
    results = []
    previous_runner = None
    for index in indices:
        if previous_runner is not None:
            multi.checked_intent(previous_runner)
        stage_dir = output / f"GD{index:02d}"
        stage_dir.mkdir()
        probe = build_probe(index, output / f"probe-GD{index:02d}")
        backend = backend_type(stage_dir, flash, visible)
        if backend.port != "GUEST-ONLY":
            raise RuntimeError("grouped guest adapter attempted physical USB")
        backend.indices, backend.probes, backend.metadata = tuple(indices), {index: probe}, metadata
        runner = continuation.BlockController(index, backend,
            v7.Journal(stage_dir / f"GD{index:02d}.jsonl"), parent, parent_hash,
            metadata, probe, identity=IDENTITY)
        prior = backend.flash.read_bytes()
        batch.record("block_started", stage=index, parent_hash=parent_hash,
                     probe_sha256=probe["program_sha256"])
        try:
            boundary, intent_sha256 = execute_block(backend, runner, batch, index)
            current = backend.flash.read_bytes()
            stage = metadata["by_index"][index]
            begin = 16 + int(stage["target_vma"], 16)
            if (digest(current[begin:begin + 256]) != stage["content_sha256"] or
                    current[SIGNED] != prior[SIGNED] or
                    current[PERSISTENT.start:begin] != prior[PERSISTENT.start:begin] or
                    current[begin + 256:PERSISTENT.stop] != prior[begin + 256:PERSISTENT.stop]):
                raise RuntimeError("grouped guest changed flash outside this data block")
            exports = backend.export_visible_13(stage_dir / "exports", baseline)
            if len(exports) != 13 or backend.backup_checks != 2:
                raise RuntimeError("grouped guest missed a full 13-export gate")
        except Exception as exc:
            if batch.events()[-1].get("event") != "block_halted":
                batch.record("block_halted", stage=index, error=str(exc),
                             writer_intent_exists=runner.intent.exists())
            raise
        parent, parent_hash, flash = runner.journal, runner.journal.events()[-1]["hash"], backend.flash
        batch.record("block_complete", stage=index, boundary_hash=parent_hash,
                     gdnext=boundary["GDNEXT"], intent_sha256=intent_sha256,
                     verified_exports=13)
        results.append({"stage": index, "GDNEXT": boundary["GDNEXT"],
                        "journal_hash": parent_hash, "intent_sha256": intent_sha256,
                        "exports": 13})
        previous_runner = runner
    batch.record("batch_complete", stages=indices, final_hash=parent_hash)
    summary = {"scope": "disposable guest only; physical grouped writer disabled",
               "physical_parent_hash": PHYSICAL_GD10_HASH,
               "source_sha256": source_hash,
               "blocks": results, "last_flash_sha256": digest(flash.read_bytes()),
               "journal_hash": batch.events()[-1]["hash"], "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", help="reserved: grouped physical USB is disabled")
    parser.add_argument("--physical-batch", action="store_true",
                        help="reserved: requires a separately reviewed enablement patch")
    parser.add_argument("--journal-dir", type=Path)
    parser.add_argument("--guest-output", type=Path)
    parser.add_argument("--guest-start", type=int, default=10)
    parser.add_argument("--guest-through", type=int, default=10)
    args = parser.parse_args()
    if args.physical_batch:
        if not PHYSICAL_GROUP_WRITER_ENABLED:
            parser.error("physical grouped USB is disabled before transport creation")
        if args.guest_output or args.port is None or args.journal_dir is None:
            parser.error("physical grouping needs an explicit port and new journal directory")
        print(json.dumps(run_physical_candidate(args.port, args.journal_dir,
                                                args.guest_through), indent=2))
        return
    if args.port or args.journal_dir:
        parser.error("physical grouped USB is disabled before transport creation")
    if args.guest_output:
        print(json.dumps(run_guest(args.guest_output, args.guest_through,
                                   first=args.guest_start), indent=2))
        return
    reviewed_physical_gd10_parent(v7.package())
    print(json.dumps({"mode": "offline audited-GD10 physical grouped candidate",
                      "parent_hash": PHYSICAL_GD10_HASH,
                      "planned_blocks": [11, 12], "physical_writer_enabled": False,
                      "recovery": "manual review of the batch, per-block journals and intents; no auto-resume"}, indent=2))


if __name__ == "__main__":
    main()
