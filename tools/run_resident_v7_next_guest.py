"""Emulator-only, one-stage v7 controller for packaged data stages GD02 onward.

The caller supplies a disposable guest USB adapter. There is no serial-port
argument or physical mode. Each phase leaves its RAM Python program for an
explicit cleanup boundary; the controller never deletes it automatically.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import tempfile

from PIL import Image

from build_resident_v7_block_probe import build as build_probe
from resident_block_ocr import decode_block
from resident_status_ocr import decode as decode_status
import run_resident_v7_usb as v7


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


class BlockController:
    def __init__(self, index: int, backend, journal: v7.Journal,
                 parent: v7.Journal, parent_hash: str, metadata: dict,
                 probe: dict, *, identity: str):
        stage = metadata["by_index"].get(index)
        if not stage or index < 2 or stage["label"] != "data":
            raise RuntimeError("only a packaged GD02 onward data stage is supported")
        indices = metadata["indices"]
        self.previous = indices[indices.index(index) - 1]
        self.next = indices[indices.index(index) + 1]
        self.index = index
        self.backend = backend
        self.journal = journal
        self.parent = parent
        self.parent_hash = parent_hash
        self.metadata = metadata
        self.identity = identity
        self.stage = stage
        self.probe = probe
        self.intent = journal.path.with_name(f"GD{index:02d}-writer-intent.json")
        probe_path = Path(probe.get("program", ""))
        if (probe.get("stage") != index or
                probe.get("target_vma") != stage["target_vma"] or
                probe.get("target_sha256") != stage["content_sha256"] or
                not probe_path.is_file() or
                not probe_path.resolve().is_relative_to((v7.ROOT / ".build").resolve()) or
                digest(probe_path.read_bytes()) != probe.get("program_sha256")):
            raise RuntimeError("source-generated block probe differs")
        # The supplied manifest and file can agree with each other while both
        # point at a different address or payload. Rebuild from the pinned v7
        # package in a fresh disposable directory before trusting either.
        with tempfile.TemporaryDirectory(prefix="v7-block-recheck-",
                                         dir=v7.ROOT / ".build") as scratch:
            regenerated = build_probe(index, Path(scratch) / "generated")
            if any(probe.get(key) != regenerated[key] for key in
                   ("stage", "program_sha256", "target_vma",
                    "target_sha256", "prefix_sha256", "native_bytes")) or \
                    probe_path.read_bytes() != Path(regenerated["program"]).read_bytes():
                raise RuntimeError("block probe differs from independently regenerated v7 bytes")
        self.probe_path = probe_path

    def require_parent(self) -> None:
        rows = self.parent.events()
        if not rows or rows[-1].get("hash") != self.parent_hash:
            raise RuntimeError("previous stage journal hash differs")
        if (rows[0].get("event") != "session_bound" or
                rows[0].get("package_sha256") != v7.ZIP_SHA256 or
                rows[0].get("device_identity_sha256") != self.identity):
            raise RuntimeError("previous stage journal package or device differs")
        boundary_event = ("stage_one_boundary_ok" if self.previous == 1
                          else "block_boundary_ok")
        observed_event = ("stage_one_postflight_observed" if self.previous == 1
                          else "block_postflight_observed")
        start_event = ("stage_one_writer_started" if self.previous == 1
                       else "block_writer_started")
        result_event = ("stage_one_writer_result" if self.previous == 1
                        else "block_writer_result")
        boundary = rows[-1]
        starts = [row for row in rows if row.get("event") == start_event]
        results = [row for row in rows if row.get("event") == result_event]
        observations = [row for row in rows if row.get("event") == observed_event]
        expected = 64 + self.index
        if (boundary.get("event") != boundary_event or
                boundary.get("index") != self.previous or
                boundary.get("gdnext") != expected or
                len(starts) != 1 or len(results) != 1 or len(observations) != 1 or
                not starts[0]["seq"] < results[0]["seq"] <
                observations[0]["seq"] < boundary["seq"] or
                starts[0].get("index") != self.previous or
                starts[0].get("program_sha256") !=
                self.metadata["by_index"][self.previous]["program_sha256"] or
                results[0].get("result") != "NATIVE 42" or
                observations[0].get("status") != expected):
            raise RuntimeError("previous stage boundary does not lead to this stage")
        result_screen = Path(results[0].get("screenshot", ""))
        if (not result_screen.is_file() or
                result_screen.resolve().parent != self.parent.path.resolve().parent or
                digest(result_screen.read_bytes()) != results[0].get("sha256") or
                digest(v7.NATIVE42_REFERENCE.read_bytes()) !=
                v7.REFERENCE_SHA256["native42"]):
            raise RuntimeError("previous stage writer result screenshot differs")
        with Image.open(result_screen) as actual, Image.open(v7.NATIVE42_REFERENCE) as reference:
            if v7.text_mask(actual.convert("RGB"), (0, 100, 120, 112)) != \
                    v7.text_mask(reference.convert("RGB"), (0, 100, 120, 112)):
                raise RuntimeError("previous stage writer did not display NATIVE 42")
        observed = observations[0]
        screen = Path(observed.get("screenshot", ""))
        if (not screen.is_file() or
                screen.resolve().parent != self.parent.path.resolve().parent or
                digest(screen.read_bytes()) != observed.get("sha256") or
                decode_status(screen) != expected):
            raise RuntimeError("previous stage boundary screenshot differs")

    def checked_screen(self, event: dict, expected: int) -> None:
        path = Path(event.get("screenshot", ""))
        decoder = decode_block if event.get("event") == "block_safety_observed" \
            else decode_status
        if (event.get("status") != expected or not path.is_file() or
                path.resolve().parent != self.journal.path.resolve().parent or
                digest(path.read_bytes()) != event.get("sha256") or
                decoder(path) != expected):
            raise RuntimeError("saved block boundary screenshot differs")

    def claim_intent(self) -> None:
        payload = {"stage": self.index, "parent_hash": self.parent_hash,
                   "package_sha256": v7.ZIP_SHA256,
                   "program_sha256": self.stage["program_sha256"],
                   "identity_sha256": self.identity}
        try:
            fd = os.open(self.intent, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError as exc:
            raise RuntimeError("durable block writer intent exists; do not replay") from exc
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(json.dumps(payload, sort_keys=True) + "\n")
            stream.flush()
            os.fsync(stream.fileno())

    def phase(self, phase: str) -> dict:
        if phase not in ("preflight", "safety", "write", "postflight"):
            raise RuntimeError("unknown block phase")
        self.require_parent()
        rows = self.journal.events()
        if rows and (rows[0].get("event") != "session_bound" or
                     rows[0].get("package_sha256") != v7.ZIP_SHA256 or
                     rows[0].get("device_identity_sha256") != self.identity):
            raise RuntimeError("block journal is bound to a different package or device")
        bound = [row for row in rows if row["event"] == "block_parent_bound"]
        if bound and (len(bound) != 1 or bound[0].get("parent_hash") !=
                      self.parent_hash or bound[0].get("stage") != self.index):
            raise RuntimeError("block journal has a different parent boundary")
        if phase == "write" and self.intent.exists():
            raise RuntimeError("durable block writer intent exists; do not replay")
        if phase == "write" and any(
                row["event"] == "block_writer_started" for row in rows):
            raise RuntimeError("block writer already started; do not replay")
        if phase in ("preflight", "safety") and any(
                row["event"] == "block_writer_started" for row in rows):
            raise RuntimeError("block writer already started")
        if phase == "postflight" and any(
                row["event"] == "block_boundary_ok" for row in rows):
            raise RuntimeError("block postflight already completed")
        if phase == "postflight" and any(
                row["event"] == "block_postflight_observed" for row in rows):
            raise RuntimeError("block postflight already observed; manual review required")
        v7.checked_identity(self.backend.info(), self.identity)
        if self.backend.ram_python_names():
            raise RuntimeError("RAM Python directory is not empty; clean manually")
        if not rows:
            self.journal.bind(self.identity)
            self.journal.record("block_parent_bound", stage=self.index,
                                parent_hash=self.parent_hash)
        now = datetime.now(timezone.utc).timestamp()
        if phase == "preflight":
            status, screen = self.backend.status_no_cleanup(self.index, "preflight")
            if status != 64 + self.index:
                raise RuntimeError(f"stage {self.index} needs GDNEXT {64+self.index}")
            self.journal.record("block_preflight_ok", status=status,
                                screenshot=str(screen), sha256=digest(screen.read_bytes()),
                                at_utc=now)
            return {"stage": self.index, "next": "manual_GDNEXT_cleanup_then_safety",
                    "flash_writer_used": False}
        preflight = next((r for r in reversed(rows)
                          if r["event"] == "block_preflight_ok"), None)
        if preflight is None:
            raise RuntimeError("block stage needs a fresh GDNEXT preflight")
        self.checked_screen(preflight, 64 + self.index)
        if phase == "safety":
            status, screen = self.backend.block_no_cleanup(self.index, self.probe_path)
            self.journal.record("block_safety_observed", status=status,
                                screenshot=str(screen), sha256=digest(screen.read_bytes()),
                                at_utc=now,
                                probe_sha256=self.probe["program_sha256"])
            if status != 42:
                raise RuntimeError(f"stage {self.index} target is not erased: {status}")
            return {"stage": self.index, "next": "manual_block_probe_cleanup_then_write",
                    "flash_writer_used": False}
        if phase == "write":
            safety = next((r for r in reversed(rows)
                           if r["event"] == "block_safety_observed"), None)
            if safety is None:
                raise RuntimeError("block writer needs a fresh independent safety probe")
            self.checked_screen(safety, 42)
            if (not 0 <= now - preflight["at_utc"] <= 300 or
                    not 0 <= now - safety["at_utc"] <= 300 or
                    safety["at_utc"] < preflight["at_utc"] or
                    safety.get("probe_sha256") != self.probe["program_sha256"]):
                raise RuntimeError("block writer read-only evidence is stale or changed")
            program = v7.checked_path(v7.PACKAGE, self.stage["program"],
                                      r"stage-\d\d-data\.py")
            # This is the only full backup pass before the flash writer. A
            # failed, partial, or timed-out export stops before durable intent.
            if not self.backend.verify_visible_backup((), self.metadata["wrappers"]):
                raise RuntimeError("13 visible Archive exports differ before block write")
            self.journal.record("block_backup_checked", phase="write", count=13)
            # USB exports can take minutes. Evidence that was fresh before
            # the export must still be fresh at the actual write boundary.
            after_backup = datetime.now(timezone.utc).timestamp()
            if (not 0 <= after_backup - preflight["at_utc"] <= 300 or
                    not 0 <= after_backup - safety["at_utc"] <= 300):
                raise RuntimeError("block writer read-only evidence expired during backup")
            # A slow USB export gives local screenshots time to be replaced.
            # Revalidate their hashes and decoded values at the write boundary.
            self.checked_screen(preflight, 64 + self.index)
            self.checked_screen(safety, 42)
            v7.checked_identity(self.backend.info(), self.identity)
            if self.backend.ram_python_names():
                raise RuntimeError("RAM Python directory changed during backup")
            self.claim_intent()
            self.journal.record("block_writer_started", index=self.index,
                                program_sha256=self.stage["program_sha256"])
            try:
                result, screen = self.backend.stage_no_cleanup(self.index, program)
            except Exception as exc:
                self.journal.record("block_writer_ambiguous", error=str(exc))
                raise RuntimeError("block writer ambiguous; do not retry") from exc
            if result != "NATIVE 42":
                raise RuntimeError("block writer did not report NATIVE 42")
            self.journal.record("block_writer_result", result=result,
                                screenshot=str(screen), sha256=digest(screen.read_bytes()))
            return {"stage": self.index, "next": "manual_stage_cleanup_then_postflight",
                    "flash_writer_used": True}
        result = next((r for r in reversed(rows)
                       if r["event"] == "block_writer_result"), None)
        if result is None:
            raise RuntimeError("block postflight needs confirmed NATIVE 42")
        screen = Path(result.get("screenshot", ""))
        if (result.get("result") != "NATIVE 42" or not screen.is_file() or
                screen.resolve().parent != self.journal.path.resolve().parent or
                digest(screen.read_bytes()) != result.get("sha256")):
            raise RuntimeError("block writer result screenshot differs")
        status, screen = self.backend.status_no_cleanup(self.index, "postflight")
        self.journal.record("block_postflight_observed", status=status,
                            screenshot=str(screen), sha256=digest(screen.read_bytes()))
        if status != 64 + self.next:
            raise RuntimeError(f"stage {self.index} postflight needs GDNEXT {64+self.next}")
        if not self.backend.verify_visible_backup((), self.metadata["wrappers"]):
            raise RuntimeError("13 visible Archive exports differ after block write")
        self.journal.record("block_backup_checked", phase="postflight", count=13)
        self.journal.record("block_boundary_ok", index=self.index,
                            gdnext=status)
        return {"stage": self.index, "next_stage": self.next,
                "GDNEXT": status, "RAM_program_left_for_manual_cleanup": True}
