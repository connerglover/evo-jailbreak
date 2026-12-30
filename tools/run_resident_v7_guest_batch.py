"""Guest-only supervised batch of v7 data stages, one guarded writer at a time.

Each stage has its own journal and durable intent. The guest bridge models
manual RAM cleanup between read-only status, block probe, writer, and
postflight. After each stage it exports all 13 visible Archive variables over
the guest USB endpoint and compares them to the pinned device backup. There
is no physical serial port option.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT
from build_resident_v7_block_probe import build as build_probe
from resident_block_ocr import decode_block
from resident_status_ocr import decode as decode_status
from validate_archive_wrap import run
from validate_resident_v7_controller import IDENTITY
from validate_resident_v7_desktop_guest import GuestDesktop, PERSISTENT, SIGNED
import run_resident_v7_next_guest as next_guest
import run_resident_v7_usb as v7


SOURCE = ROOT / ".build/v7-stage1-guest-vk7lkftm/guest/working.flash"
SOURCE_SHA256 = "b98d2028d32bdb5c8c18219b2a9db50d7436fe9de687951e5d9c248a6246d223"
PARENT = ROOT / ".build/v7-stage1-guest-vk7lkftm/guest/v7-stage1.jsonl"
PARENT_HASH = "dc28eefde8a1616f35f15711721073c1fee3d9302e2b16e9b48697d1a0568cbd"


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def visible_snapshot(image: bytes) -> tuple[tuple[int, int, int, str], ...]:
    records = [item for item in entries(image)
               if item.status == 255 and item.name != "GCFIXB"]
    if len(records) != 13:
        raise RuntimeError("guest source lacks exactly 13 active visible Archive records")
    return tuple((item.type_id, item.length, item.header,
                  digest(image[16 + item.data:16 + item.header + 44]))
                 for item in records)


class BatchGuest(GuestDesktop):
    def __init__(self, output: Path, source: Path,
                 visible: tuple[tuple[int, int, int, str], ...]):
        super().__init__(output, source)
        self.expected_visible = visible
        self.backup_checks = 0

    def verify_visible_backup(self, extra: tuple[str, ...], manifest: dict) -> bool:
        self.backup_checks += 1
        return extra == () and visible_snapshot(self.flash.read_bytes()) == self.expected_visible

    def status_no_cleanup(self, index: int, phase: str) -> tuple[int, Path]:
        screen = self.run_program(v7.PACKAGE / "GDNEXT.py", "GDNEXT",
                                  f"batch-GD{index:02d}-{phase}-status")
        return decode_status(screen), screen

    def block_no_cleanup(self, index: int, program: Path) -> tuple[int, Path]:
        screen = self.run_program(program, f"GDBK{index:02d}",
                                  f"batch-GD{index:02d}-safety")
        return decode_block(screen), screen

    def stage_no_cleanup(self, index: int, program: Path) -> tuple[str, Path]:
        screen = self.run_program(program, f"GD{index:02d}",
                                  f"batch-GD{index:02d}-one-writer")
        self.native42(screen)
        return "NATIVE 42", screen

    def export_visible_13(self, output: Path, expected: dict | None = None) -> dict:
        """Read 13 real USB exports; compare against this guest's starting state."""
        output.mkdir()
        before = self.flash.read_bytes()[PERSISTENT]
        directory = output / "directory.cbor"
        run(output / "directory.txt", str(self.cli), "run", str(self.bundle),
            "--flash-file", str(self.flash), "--usb-get",
            "hh01/inf/res?name=directory", "--usb-out", str(directory))
        rows = self.client.cbor_loads(directory.read_bytes(),
                                      reject_duplicate_keys=True)["data"]
        archived = [row for row in rows if row.get("mem")]
        by_name = {}
        for row in archived:
            name = self.client.directory_display_name(row)
            if name in by_name:
                raise RuntimeError(f"duplicate guest USB Archive name {name}")
            by_name[name] = row
        if len(by_name) != 13 or (expected is not None and set(by_name) != set(expected)):
            raise RuntimeError("guest USB Archive directory differs from 13-file source")
        exports = {}
        for name, row in sorted(by_name.items()):
            item = None if expected is None else expected[name]
            if item is not None and (row.get("type") != item["type"] or
                                     row.get("size") != item["size"]):
                raise RuntimeError(f"guest USB directory metadata differs for {name}")
            path = output / f"{name}.cbor"
            if path.exists():
                raise RuntimeError("guest USB export path already exists")
            resource = "hh01/xfr/" + self.client.variable_resource_name(row)
            run(output / f"{name}.txt", str(self.cli), "run", str(self.bundle),
                "--flash-file", str(self.flash), "--usb-get", resource,
                "--usb-out", str(path))
            body = path.read_bytes()
            raw = body + self.client.evo_checksum(body).to_bytes(2, "big")
            observed = {"type": row["type"], "size": row["size"],
                        "bytes": len(raw), "sha256": digest(raw)}
            if item is not None and observed != item:
                raise RuntimeError(f"guest USB export differs from source: {name}")
            exports[name] = observed
        if self.flash.read_bytes()[PERSISTENT] != before:
            raise RuntimeError("guest USB exports changed persistent flash")
        return exports


def run_batch(output: Path, through: int = 3) -> dict:
    metadata = v7.package()
    indices = [index for index in metadata["indices"]
               if 2 <= index <= through and metadata["by_index"][index]["label"] == "data"]
    if (not indices or indices[0] != 2 or through != indices[-1] or
            through > 42 or output.exists()):
        raise RuntimeError("batch needs a new output and a packaged GD02..GD42 data boundary")
    source = SOURCE.read_bytes()
    if digest(source) != SOURCE_SHA256:
        raise RuntimeError("pinned GD01 guest flash differs")
    visible = visible_snapshot(source)
    output.mkdir()
    batch = v7.Journal(output / "batch.jsonl")
    batch.bind(IDENTITY)
    batch.record("batch_source", source_sha256=SOURCE_SHA256,
                 parent_hash=PARENT_HASH, stages=indices)
    source_folder = output / "source"
    source_folder.mkdir()
    source_guest = BatchGuest(source_folder, SOURCE, visible)
    source_exports = source_guest.export_visible_13(source_folder / "exports")
    (output / "source-exports.json").write_text(json.dumps(source_exports, indent=2) + "\n")
    batch.record("source_exports_checked", count=len(source_exports),
                 manifest_sha256=digest((output / "source-exports.json").read_bytes()))
    parent, parent_hash, flash = PARENT, PARENT_HASH, SOURCE
    results = []
    for index in indices:
        folder = output / f"GD{index:02d}"
        folder.mkdir()
        probe = build_probe(index, output / f"probe-GD{index:02d}")
        guest = BatchGuest(folder, flash, visible)
        before = guest.flash.read_bytes()
        stage = metadata["by_index"][index]
        controller = next_guest.BlockController(index, guest,
            v7.Journal(folder / f"GD{index:02d}.jsonl"), v7.Journal(parent),
            parent_hash, metadata, probe, identity=IDENTITY)
        batch.record("before_stage", index=index,
                     parent_hash=parent_hash, program_sha256=stage["program_sha256"])
        controller.phase("preflight")
        if guest.ram_python_names() != ["GDNEXT"]:
            raise RuntimeError("batch preflight did not leave GDNEXT in RAM")
        guest.cleanup("GDNEXT")  # Guest bridge models the operator's manual deletion.
        controller.phase("safety")
        if guest.ram_python_names() != [f"GDBK{index:02d}"]:
            raise RuntimeError("batch safety did not leave its probe in RAM")
        guest.cleanup(f"GDBK{index:02d}")
        controller.phase("write")  # Exactly one 256-byte writer per stage.
        if guest.ram_python_names() != [f"GD{index:02d}"]:
            raise RuntimeError("batch writer did not leave its program in RAM")
        guest.cleanup(f"GD{index:02d}")
        boundary = controller.phase("postflight")
        if guest.ram_python_names() != ["GDNEXT"]:
            raise RuntimeError("batch postflight did not leave GDNEXT in RAM")
        guest.cleanup("GDNEXT")
        after = guest.flash.read_bytes()
        begin = 16 + int(stage["target_vma"], 16)
        if (digest(after[begin:begin + 256]) != stage["content_sha256"] or
                after[SIGNED] != before[SIGNED] or
                after[PERSISTENT.start:begin] != before[PERSISTENT.start:begin] or
                after[begin + 256:PERSISTENT.stop] !=
                before[begin + 256:PERSISTENT.stop]):
            raise RuntimeError(f"GD{index:02d} changed bytes outside its block")
        exports = guest.export_visible_13(folder / "exports", source_exports)
        if len(exports) != 13 or guest.backup_checks != 2:
            raise RuntimeError("stage missed a visible backup check")
        parent = controller.journal.path
        parent_hash = controller.journal.events()[-1]["hash"]
        flash = guest.flash
        batch.record("stage_committed", index=index, stage_journal_hash=parent_hash,
                     gdnext=boundary["GDNEXT"], exports_sha256={
                         name: item["sha256"] for name, item in exports.items()})
        results.append({"index": index, "GDNEXT": boundary["GDNEXT"],
                        "stage_journal_hash": parent_hash,
                        "target_sha256": stage["content_sha256"],
                        "visible_exports_verified": 13,
                        "per_phase_backup_checks": guest.backup_checks})
    summary = {"source_sha256": SOURCE_SHA256, "stages": results,
               "master_journal": str(batch.path), "last_flash_sha256": digest(flash.read_bytes()),
               "scope": "disposable guest only; no physical USB mode",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--through", type=int, default=3,
                        help="last packaged data stage to exercise, starting at GD02")
    args = parser.parse_args()
    target = Path(tempfile.mkdtemp(prefix="v7-guest-batch-reserve-", dir=ROOT / ".build"))
    target.rmdir()
    print(json.dumps(run_batch(target, args.through), indent=2))
