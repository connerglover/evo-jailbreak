"""Disabled physical candidate for bounded, supervised v7 data-block runs.

The offline plan is anchored to the audited physical GD06 boundary. Actual
execution is available only through run_guest_batch() on disposable emulator
flash. Every data block uses BlockController's own intent, 13-file prewrite and
postflight gates, independent status/target probes, and unique screenshots.
The temporary RAM program is deleted only when its exact name is present.
No command-line option can connect to a physical USB port or enable writers.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image

from audit_launcher_registry import ROOT
from build_resident_v7_block_probe import build as build_probe
from resident_block_ocr import decode_block
from resident_status_ocr import decode as decode_status
from run_resident_v7_guest_batch import BatchGuest as PriorBatchGuest, visible_snapshot
from validate_resident_v7_controller import IDENTITY
from validate_resident_v7_desktop_guest import PERSISTENT, SIGNED
import run_resident_v7_gd04_usb as gd04
import run_resident_v7_gd05_usb as gd05
import run_resident_v7_gd06_usb as gd06
import run_resident_v7_gd07_usb as gd07
import run_resident_v7_next_guest as continuation
import run_resident_v7_usb as v7


PHYSICAL_MULTIBLOCK_WRITER_ENABLED = False
PHYSICAL_PARENT_HASH = "2f3a0c01ec6344d6926e0147668c9f0be4dd6e7962d76a72c439c3552cc2a30c"
PHYSICAL_PARENT_FILE_SHA256 = "a93a376296c8cd12827dcdea575b1a2386f1283a8945648f67e46fb1714a180c"
PHYSICAL_INTENT_SHA256 = "058650373c225315bd22075b79d52bdab6f0f22d5631cc9cab44205a311d6e55"
PHYSICAL_SCREEN_SHA256 = {
    "block_preflight_ok": "1e97e99fc94537d13a00483da276fd6ac6945876857e32b1b52c7d6815297d7b",
    "block_safety_observed": "4b77d3835bf21fc785b044b6ee5704506b5ed51ed285a93939195ecbb80010fd",
    "block_writer_result": "0017e70e345d043279616e75f1ee76098a04fa6860c3cd25ca5da3ded413d168",
    "block_postflight_observed": "0e9151f0641165f64d68fc940794e3b5b7d9cccbc9ada6ef3f51a80db7214d34",
}
PHYSICAL_GD05_HASH = "d10865257849542e9712e96b75a0dbf0c5d9357dcd62e02e568f692393aae0ec"
PHYSICAL_GD05_FILE_SHA256 = "b3b6c6e05a6a272e77e487114f5c8f470328ab0ff9228b614543b08fe9a6f1ea"
PHYSICAL_GD05_INTENT_SHA256 = "7a99a08b2ba03967cf030867cdff4d1fa4c14a75ea0fd27f391e1745e22e65aa"
PHYSICAL_GD05_PROBE_SHA256 = "aaaab1d5e1887d2e1a561fc3214b82a9075f2b4ce9b6d2fc4bfe8adf53845184"
PHYSICAL_GD05_SCREENS = {
    "block_preflight_ok": "0e9151f0641165f64d68fc940794e3b5b7d9cccbc9ada6ef3f51a80db7214d34",
    "block_safety_observed": "c80c22f0f71a7dde5099230ba089067a3f5c45e051187dbeb3d148662892781b",
    "block_writer_result": "65bc280a33d7aa38537eb8884b4cc1ef298d38b8e938586917afb80b3bd708d8",
    "block_postflight_observed": "d99a077e195efcf44a95f3d55e11ef7ea584f9bec226219f7a2bf1144b20f38d",
}
PHYSICAL_GD06_HASH = "836d7dc4a743c9d0a10d3a73e8b100ed6ee7967c502a63189f474d463d333a37"
PHYSICAL_GD06_FILE_SHA256 = "b8d1e7fac4901f134ab5ac671331402cf7f6ff41eb0aee6ea45c6f6e21f07124"
PHYSICAL_GD06_INTENT_SHA256 = "b090cc50ea107b1d2c89a7bd4108d86ff24d7a6ba96340735bc6a85e71942b98"
PHYSICAL_GD06_PROBE_SHA256 = "352450315d85abbdac2f64d5d2b9868c7947cbb75dd1e7eeade9cc7d9421aadc"
PHYSICAL_GD06_SCREENS = {
    "block_preflight_ok": "b6a75e51952a4be30de65688d5b73bf48d26b84e41605eac619f6926717ef211",
    "block_safety_observed": "c167d3d8f6e8d353dbb3e5a599f8997589f871927999fb51fb51c7805c221da0",
    "block_writer_result": "b6a5edd2c587ac94b6013bab6cf2f58977c5ae32c43af3297bdbdf1bdde636ef",
    "block_postflight_observed": "f34ef8d35c3261c909e624070969b3b7d29a2ef4a8d85995ebd46b3b333524e1",
}
PHYSICAL_GD07_HASH = "ac489b7dde2738752938ecb87256f7a430fa4057f71d0b003dea91e83b756c48"
PHYSICAL_GD07_FILE_SHA256 = "af416d4c6783006c1bd538ea6aa00e96762dc0c909f7079deaeb84be5e4bafd1"
PHYSICAL_GD07_INTENT_SHA256 = "7422d6fe8963e3e86de9c15f1742e81a1b9c7cb696fe497b82fdc2747667dcac"
PHYSICAL_GD07_SCREENS = {
    "block_preflight_ok": "f34ef8d35c3261c909e624070969b3b7d29a2ef4a8d85995ebd46b3b333524e1",
    "block_safety_observed": "4294f2db1228d6e872b9ec840478282c9505f041e2e9054c8c8c5660993df87e",
    "block_writer_result": "a8ff381bd5aef37947f43cf23e9bd9117863c0ccf3f3f10184746e7fcf11a3d4",
    "block_postflight_observed": "010233a05533e1efbbff12542362562607e910bf862dea0d256e9c78aa3f7066",
}
GUEST_SOURCE = ROOT / ".build/v7-multiblock-guest-gd05-gd06/GD06/working.flash"
GUEST_SOURCE_SHA256 = "6ddc0793bd3deee5ac47edb2e3c957e7b12e4dcc2d3d426e0573e5a9d30605f5"
GUEST_PARENT = ROOT / ".build/v7-multiblock-guest-gd05-gd06/GD06/GD06.jsonl"
GUEST_PARENT_HASH = "82797987e9b59d516bd7efee2ac84d00c804eb8e28731b76adbabb01979c0db5"


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def data_indices(metadata: dict, first: int = 8, through: int = 11,
                 *, minimum: int = 8) -> list[int]:
    indices = [index for index in metadata["indices"]
               if first <= index <= through and metadata["by_index"][index]["label"] == "data"]
    if (not indices or indices[0] != first or indices[-1] != through or
            first < minimum or through > 42 or len(indices) > 4):
        raise RuntimeError("candidate needs one to four packaged data blocks")
    return indices


def reviewed_physical_parent(metadata: dict) -> v7.Journal:
    """Read local evidence only; never opens a calculator transport."""
    directory = gd04.DIRECTORY
    gd04.reviewed_parent(directory, metadata)
    if gd04.pinned_probe()["program_sha256"] != gd04.PROBE_SHA256:
        raise RuntimeError("reviewed physical GD04 probe differs")
    path = directory / "v7-GD04.jsonl"
    intent = directory / "GD04-writer-intent.json"
    rows = v7.Journal(path).events()
    events = ("session_bound", "block_parent_bound", "block_preflight_ok",
              "block_safety_observed", "block_backup_checked", "block_writer_started",
              "block_writer_result", "block_postflight_observed",
              "block_backup_checked", "block_boundary_ok")
    if (digest(path.read_bytes()) != PHYSICAL_PARENT_FILE_SHA256 or
            digest(intent.read_bytes()) != PHYSICAL_INTENT_SHA256 or
            len(rows) != len(events) or tuple(row["event"] for row in rows) != events or
            rows[-1].get("hash") != PHYSICAL_PARENT_HASH or
            rows[1].get("parent_hash") != gd04.PARENT_HASH or
            rows[1].get("stage") != 4 or
            rows[3].get("probe_sha256") != gd04.PROBE_SHA256 or
            rows[5].get("index") != 4 or
            rows[5].get("program_sha256") != metadata["by_index"][4]["program_sha256"] or
            rows[6].get("result") != "NATIVE 42" or
            rows[9].get("index") != 4 or rows[9].get("gdnext") != 69 or
            [(rows[i].get("phase"), rows[i].get("count")) for i in (4, 8)] !=
            [("write", 13), ("postflight", 13)]):
        raise RuntimeError("audited physical GD04 journal or intent differs")
    expected_intent = {"stage": 4, "parent_hash": gd04.PARENT_HASH,
                       "package_sha256": v7.ZIP_SHA256,
                       "program_sha256": metadata["by_index"][4]["program_sha256"],
                       "identity_sha256": v7.DEVICE_IDENTITY_SHA256}
    if json.loads(intent.read_text()) != expected_intent:
        raise RuntimeError("audited physical GD04 intent payload differs")
    for row in rows:
        expected = PHYSICAL_SCREEN_SHA256.get(row["event"])
        if expected is None:
            continue
        screen = Path(row.get("screenshot", ""))
        if (not screen.is_file() or screen.resolve().parent != directory.resolve() or
                row.get("sha256") != expected or digest(screen.read_bytes()) != expected):
            raise RuntimeError("audited physical GD04 screenshot differs")
    if (decode_status(Path(rows[2]["screenshot"])) != 68 or
            decode_block(Path(rows[3]["screenshot"])) != 42 or
            decode_status(Path(rows[7]["screenshot"])) != 69):
        raise RuntimeError("audited physical GD04 status or block differs")
    with Image.open(Path(rows[6]["screenshot"])) as actual, \
            Image.open(v7.NATIVE42_REFERENCE) as reference:
        if v7.text_mask(actual.convert("RGB"), (0, 100, 120, 112)) != \
                v7.text_mask(reference.convert("RGB"), (0, 100, 120, 112)):
            raise RuntimeError("audited physical GD04 writer result differs")
    return v7.Journal(path)


def reviewed_physical_gd05_parent(metadata: dict) -> v7.Journal:
    """Pin the current physical continuation point: GD05 complete, GD06 next."""
    reviewed_physical_parent(metadata)
    if gd05.pinned_probe()["program_sha256"] != PHYSICAL_GD05_PROBE_SHA256:
        raise RuntimeError("reviewed physical GD05 probe differs")
    directory = gd04.DIRECTORY
    path = directory / "v7-GD05.jsonl"
    intent = directory / "GD05-writer-intent.json"
    rows = v7.Journal(path).events()
    events = ("session_bound", "block_parent_bound", "block_preflight_ok",
              "block_safety_observed", "block_backup_checked", "block_writer_started",
              "block_writer_result", "block_postflight_observed",
              "block_backup_checked", "block_boundary_ok")
    if (digest(path.read_bytes()) != PHYSICAL_GD05_FILE_SHA256 or
            digest(intent.read_bytes()) != PHYSICAL_GD05_INTENT_SHA256 or
            len(rows) != len(events) or tuple(row["event"] for row in rows) != events or
            rows[-1].get("hash") != PHYSICAL_GD05_HASH or
            rows[1].get("parent_hash") != PHYSICAL_PARENT_HASH or
            rows[1].get("stage") != 5 or rows[5].get("index") != 5 or
            rows[5].get("program_sha256") != metadata["by_index"][5]["program_sha256"] or
            rows[3].get("probe_sha256") != PHYSICAL_GD05_PROBE_SHA256 or
            rows[6].get("result") != "NATIVE 42" or
            rows[9].get("index") != 5 or rows[9].get("gdnext") != 70 or
            [(rows[i].get("phase"), rows[i].get("count")) for i in (4, 8)] !=
            [("write", 13), ("postflight", 13)]):
        raise RuntimeError("audited physical GD05 journal or intent differs")
    expected_intent = {"stage": 5, "parent_hash": PHYSICAL_PARENT_HASH,
                       "package_sha256": v7.ZIP_SHA256,
                       "program_sha256": metadata["by_index"][5]["program_sha256"],
                       "identity_sha256": v7.DEVICE_IDENTITY_SHA256}
    if json.loads(intent.read_text()) != expected_intent:
        raise RuntimeError("audited physical GD05 intent payload differs")
    for row in rows:
        expected = PHYSICAL_GD05_SCREENS.get(row["event"])
        if expected is None:
            continue
        screen = Path(row.get("screenshot", ""))
        if (not screen.is_file() or screen.resolve().parent != directory.resolve() or
                row.get("sha256") != expected or digest(screen.read_bytes()) != expected):
            raise RuntimeError("audited physical GD05 screenshot differs")
    if (decode_status(Path(rows[2]["screenshot"])) != 69 or
            decode_block(Path(rows[3]["screenshot"])) != 42 or
            decode_status(Path(rows[7]["screenshot"])) != 70):
        raise RuntimeError("audited physical GD05 status or block differs")
    with Image.open(Path(rows[6]["screenshot"])) as actual, \
            Image.open(v7.NATIVE42_REFERENCE) as reference:
        if v7.text_mask(actual.convert("RGB"), (0, 100, 120, 112)) != \
                v7.text_mask(reference.convert("RGB"), (0, 100, 120, 112)):
            raise RuntimeError("audited physical GD05 writer result differs")
    return v7.Journal(path)


def reviewed_physical_gd06_parent(metadata: dict) -> v7.Journal:
    """Pin the current physical continuation point: GD06 complete, GD07 next."""
    reviewed_physical_gd05_parent(metadata)
    if gd06.pinned_probe()["program_sha256"] != PHYSICAL_GD06_PROBE_SHA256:
        raise RuntimeError("reviewed physical GD06 probe differs")
    directory = gd04.DIRECTORY
    path = directory / "v7-GD06.jsonl"
    intent = directory / "GD06-writer-intent.json"
    rows = v7.Journal(path).events()
    events = ("session_bound", "block_parent_bound", "block_preflight_ok",
              "block_safety_observed", "block_backup_checked", "block_writer_started",
              "block_writer_result", "block_postflight_observed",
              "block_backup_checked", "block_boundary_ok")
    if (digest(path.read_bytes()) != PHYSICAL_GD06_FILE_SHA256 or
            digest(intent.read_bytes()) != PHYSICAL_GD06_INTENT_SHA256 or
            len(rows) != len(events) or tuple(row["event"] for row in rows) != events or
            rows[-1].get("hash") != PHYSICAL_GD06_HASH or
            rows[1].get("parent_hash") != PHYSICAL_GD05_HASH or
            rows[1].get("stage") != 6 or rows[5].get("index") != 6 or
            rows[5].get("program_sha256") != metadata["by_index"][6]["program_sha256"] or
            rows[3].get("probe_sha256") != PHYSICAL_GD06_PROBE_SHA256 or
            rows[6].get("result") != "NATIVE 42" or
            rows[9].get("index") != 6 or rows[9].get("gdnext") != 71 or
            [(rows[i].get("phase"), rows[i].get("count")) for i in (4, 8)] !=
            [("write", 13), ("postflight", 13)]):
        raise RuntimeError("audited physical GD06 journal or intent differs")
    expected_intent = {"stage": 6, "parent_hash": PHYSICAL_GD05_HASH,
                       "package_sha256": v7.ZIP_SHA256,
                       "program_sha256": metadata["by_index"][6]["program_sha256"],
                       "identity_sha256": v7.DEVICE_IDENTITY_SHA256}
    if json.loads(intent.read_text()) != expected_intent:
        raise RuntimeError("audited physical GD06 intent payload differs")
    for row in rows:
        expected = PHYSICAL_GD06_SCREENS.get(row["event"])
        if expected is None:
            continue
        screen = Path(row.get("screenshot", ""))
        if (not screen.is_file() or screen.resolve().parent != directory.resolve() or
                row.get("sha256") != expected or digest(screen.read_bytes()) != expected):
            raise RuntimeError("audited physical GD06 screenshot differs")
    if (decode_status(Path(rows[2]["screenshot"])) != 70 or
            decode_block(Path(rows[3]["screenshot"])) != 42 or
            decode_status(Path(rows[7]["screenshot"])) != 71):
        raise RuntimeError("audited physical GD06 status or block differs")
    with Image.open(Path(rows[6]["screenshot"])) as actual, \
            Image.open(v7.NATIVE42_REFERENCE) as reference:
        if v7.text_mask(actual.convert("RGB"), (0, 100, 120, 112)) != \
                v7.text_mask(reference.convert("RGB"), (0, 100, 120, 112)):
            raise RuntimeError("audited physical GD06 writer result differs")
    return v7.Journal(path)


def reviewed_physical_gd07_parent(metadata: dict) -> v7.Journal:
    """Pin audited GD07 as the latest physical parent, without using USB."""
    reviewed_physical_gd06_parent(metadata)
    if gd07.pinned_probe()["program_sha256"] != gd07.PROBE_SHA256:
        raise RuntimeError("reviewed physical GD07 probe differs")
    directory = gd04.DIRECTORY
    path = directory / "v7-GD07.jsonl"
    intent = directory / "GD07-writer-intent.json"
    rows = v7.Journal(path).events()
    events = ("session_bound", "block_parent_bound", "block_preflight_ok",
              "block_safety_observed", "block_backup_checked", "block_writer_started",
              "block_writer_result", "block_postflight_observed",
              "block_backup_checked", "block_boundary_ok")
    if (digest(path.read_bytes()) != PHYSICAL_GD07_FILE_SHA256 or
            digest(intent.read_bytes()) != PHYSICAL_GD07_INTENT_SHA256 or
            len(rows) != len(events) or tuple(row["event"] for row in rows) != events or
            rows[0].get("package_sha256") != v7.ZIP_SHA256 or
            rows[0].get("device_identity_sha256") != v7.DEVICE_IDENTITY_SHA256 or
            rows[-1].get("hash") != PHYSICAL_GD07_HASH or
            rows[1].get("parent_hash") != PHYSICAL_GD06_HASH or
            rows[1].get("stage") != 7 or rows[5].get("index") != 7 or
            rows[5].get("program_sha256") != metadata["by_index"][7]["program_sha256"] or
            rows[3].get("probe_sha256") != gd07.PROBE_SHA256 or
            rows[6].get("result") != "NATIVE 42" or
            rows[9].get("index") != 7 or rows[9].get("gdnext") != 72 or
            [(rows[i].get("phase"), rows[i].get("count")) for i in (4, 8)] !=
            [("write", 13), ("postflight", 13)]):
        raise RuntimeError("audited physical GD07 journal or intent differs")
    expected_intent = {"stage": 7, "parent_hash": PHYSICAL_GD06_HASH,
                       "package_sha256": v7.ZIP_SHA256,
                       "program_sha256": metadata["by_index"][7]["program_sha256"],
                       "identity_sha256": v7.DEVICE_IDENTITY_SHA256}
    if json.loads(intent.read_text()) != expected_intent:
        raise RuntimeError("audited physical GD07 intent payload differs")
    for row in rows:
        expected = PHYSICAL_GD07_SCREENS.get(row["event"])
        if expected is None:
            continue
        screen = Path(row.get("screenshot", ""))
        if (not screen.is_file() or screen.resolve().parent != directory.resolve() or
                row.get("sha256") != expected or digest(screen.read_bytes()) != expected):
            raise RuntimeError("audited physical GD07 screenshot differs")
    if (decode_status(Path(rows[2]["screenshot"])) != 71 or
            decode_block(Path(rows[3]["screenshot"])) != 42 or
            decode_status(Path(rows[7]["screenshot"])) != 72):
        raise RuntimeError("audited physical GD07 status or block differs")
    with Image.open(Path(rows[6]["screenshot"])) as actual, \
            Image.open(v7.NATIVE42_REFERENCE) as reference:
        if v7.text_mask(actual.convert("RGB"), (0, 100, 120, 112)) != \
                v7.text_mask(reference.convert("RGB"), (0, 100, 120, 112)):
            raise RuntimeError("audited physical GD07 writer result differs")
    return v7.Journal(path)


class DataDesktop(v7.DesktopUsb):
    """Concrete phase methods; physical writer is unreachable in this build."""

    read_only_get_file_timeout_seconds = 90

    def status_no_cleanup(self, index: int, phase: str):
        if phase not in ("preflight", "postflight") or index not in self.indices:
            raise RuntimeError("multi-block status requested outside reviewed plan")
        screen = self.run_program(v7.PACKAGE / "GDNEXT.py", "GDNEXT",
                                  f"v7-multi-GD{index:02d}-{phase}")
        return decode_status(screen), screen

    def block_no_cleanup(self, index: int, program: Path):
        probe = self.probes.get(index)
        if (index not in self.indices or probe is None or
                program.resolve() != Path(probe["program"]).resolve() or
                digest(program.read_bytes()) != probe["program_sha256"]):
            raise RuntimeError("multi-block target probe differs")
        screen = self.run_program(program, f"GDBK{index:02d}",
                                  f"v7-multi-GD{index:02d}-safety")
        return decode_block(screen), screen

    def stage_no_cleanup(self, index: int, program: Path):
        if self.port != "GUEST-ONLY" or PHYSICAL_MULTIBLOCK_WRITER_ENABLED:
            raise RuntimeError("physical multi-block writer is disabled")
        stage = self.metadata["by_index"].get(index)
        if (index not in self.indices or stage is None or
                program.resolve() != v7.checked_path(v7.PACKAGE, stage["program"],
                    r"stage-\d\d-data\.py").resolve() or
                digest(program.read_bytes()) != stage["program_sha256"]):
            raise RuntimeError("multi-block writer differs from v7 package")
        screen = self.run_program(program, f"GD{index:02d}",
                                  f"v7-multi-GD{index:02d}-writer")
        self.native42(screen)
        return "NATIVE 42", screen


class GuestDataDesktop(DataDesktop, PriorBatchGuest):
    """Actual disposable guest USB/key path with source Archive snapshots."""


def checked_cleanup(backend, name: str, batch: v7.Journal, index: int) -> None:
    if backend.ram_python_names() != [name]:
        raise RuntimeError(f"GD{index:02d} cleanup needs exactly {name} in RAM")
    batch.record("cleanup_started", stage=index, name=name)
    backend.cleanup(name)
    if backend.ram_python_names():
        raise RuntimeError(f"GD{index:02d} cleanup left a RAM Python program")
    batch.record("cleanup_confirmed", stage=index, name=name)


def checked_intent(runner: continuation.BlockController) -> str:
    expected = {"stage": runner.index, "parent_hash": runner.parent_hash,
                "package_sha256": v7.ZIP_SHA256,
                "program_sha256": runner.stage["program_sha256"],
                "identity_sha256": runner.identity}
    if not runner.intent.is_file() or json.loads(runner.intent.read_text()) != expected:
        raise RuntimeError(f"GD{runner.index:02d} writer intent is missing or changed")
    return digest(runner.intent.read_bytes())


def run_guest_batch(output: Path, through: int = 8, *,
                    guest_backend_type=GuestDataDesktop) -> dict:
    """New, bounded guest run; never accepts a serial port or physical flash."""
    if not issubclass(guest_backend_type, GuestDataDesktop):
        raise RuntimeError("multi-block test backend must be a disposable guest adapter")
    metadata = v7.package()
    plan = data_indices(metadata, 7, through, minimum=7)
    reviewed_physical_gd06_parent(metadata)  # Package is based on this audited boundary.
    source = GUEST_SOURCE.read_bytes()
    if digest(source) != GUEST_SOURCE_SHA256 or output.exists():
        raise RuntimeError("pinned post-GD04 guest source or new output differs")
    parent = v7.Journal(GUEST_PARENT)
    if parent.events()[-1]["hash"] != GUEST_PARENT_HASH:
        raise RuntimeError("pinned guest GD04 parent differs")
    visible = visible_snapshot(source)
    output.mkdir()
    batch = v7.Journal(output / "batch.jsonl")
    batch.bind(IDENTITY)
    batch.record("plan", parent_sha256=GUEST_PARENT_HASH,
                 source_sha256=GUEST_SOURCE_SHA256, data_indices=plan,
                 max_blocks=4, scope="disposable guest only")
    source_folder = output / "source"
    source_folder.mkdir()
    source_guest = PriorBatchGuest(source_folder, GUEST_SOURCE, visible)
    source_exports = source_guest.export_visible_13(source_folder / "exports")
    batch.record("source_exports_checked", count=len(source_exports),
                 exports_sha256={name: row["sha256"] for name, row in source_exports.items()})
    flash, parent_hash = GUEST_SOURCE, GUEST_PARENT_HASH
    results = []
    previous_runner = None
    for index in plan:
        if previous_runner is not None:
            checked_intent(previous_runner)
        stage_dir = output / f"GD{index:02d}"
        stage_dir.mkdir()
        probe = build_probe(index, output / f"probe-GD{index:02d}")
        backend = guest_backend_type(stage_dir, flash, visible)
        if backend.port != "GUEST-ONLY":
            raise RuntimeError("multi-block guest adapter attempted physical USB")
        backend.indices = tuple(plan)
        backend.probes = {index: probe}
        backend.metadata = metadata
        before = backend.flash.read_bytes()
        runner = continuation.BlockController(index, backend,
            v7.Journal(stage_dir / f"GD{index:02d}.jsonl"), parent, parent_hash,
            metadata, probe, identity=IDENTITY)
        batch.record("block_started", stage=index, parent_hash=parent_hash,
                     probe_sha256=probe["program_sha256"])
        try:
            runner.phase("preflight")
            checked_cleanup(backend, "GDNEXT", batch, index)
            runner.phase("safety")
            checked_cleanup(backend, f"GDBK{index:02d}", batch, index)
            runner.phase("write")
            checked_cleanup(backend, f"GD{index:02d}", batch, index)
            boundary = runner.phase("postflight")
            checked_cleanup(backend, "GDNEXT", batch, index)
            intent_sha256 = checked_intent(runner)
            after = backend.flash.read_bytes()
            stage = metadata["by_index"][index]
            begin = 16 + int(stage["target_vma"], 16)
            if (digest(after[begin:begin + 256]) != stage["content_sha256"] or
                    after[SIGNED] != before[SIGNED] or
                    after[PERSISTENT.start:begin] != before[PERSISTENT.start:begin] or
                    after[begin + 256:PERSISTENT.stop] !=
                    before[begin + 256:PERSISTENT.stop]):
                raise RuntimeError("multi-block guest changed flash outside the block")
            exports = backend.export_visible_13(stage_dir / "exports", source_exports)
            if backend.backup_checks != 2 or len(exports) != 13:
                raise RuntimeError("multi-block guest missed a full backup gate")
        except Exception as exc:
            batch.record("block_halted", stage=index, error=str(exc),
                         writer_intent_exists=runner.intent.exists())
            raise
        parent, parent_hash, flash = runner.journal, runner.journal.events()[-1]["hash"], backend.flash
        batch.record("block_committed", stage=index, boundary_hash=parent_hash,
                     gdnext=boundary["GDNEXT"], verified_exports=13,
                     intent_sha256=intent_sha256)
        results.append({"stage": index, "GDNEXT": boundary["GDNEXT"],
                        "journal_hash": parent_hash, "verified_exports": 13,
                        "writer_intent": str(runner.intent),
                        "intent_sha256": intent_sha256})
        previous_runner = runner
    summary = {"scope": "disposable guest only; physical writer disabled",
               "source_sha256": GUEST_SOURCE_SHA256, "blocks": results,
               "last_flash_sha256": digest(flash.read_bytes()),
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", help="reserved; physical continuation is disabled")
    parser.add_argument("--guest-output", type=Path)
    parser.add_argument("--guest-through", type=int, default=8)
    args = parser.parse_args()
    if args.port:
        parser.error("physical multi-block writer is disabled before USB access")
    if args.guest_output:
        print(json.dumps(run_guest_batch(args.guest_output, args.guest_through), indent=2))
        return
    metadata = v7.package()
    reviewed_physical_gd07_parent(metadata)
    print(json.dumps({"mode": "offline audited-GD07 continuation plan",
                      "parent_hash": PHYSICAL_GD07_HASH,
                      "next_blocks": data_indices(metadata, 8, 11),
                      "one_use_intent_per_block": True,
                      "full_backup_passes_per_block": 2,
                      "physical_writer_enabled": PHYSICAL_MULTIBLOCK_WRITER_ENABLED}, indent=2))


if __name__ == "__main__":
    main()
