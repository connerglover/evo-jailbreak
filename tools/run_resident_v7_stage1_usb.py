"""Supervised v7 GD01 continuation; physical writer remains review-gated.

Each phase is a separate invocation. The operator removes only the temporary
RAM Python program between phases and confirms an empty RAM Python directory.
This module never calls RAM cleanup on the physical path.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path

from resident_status_ocr import decode
from resident_gd01_safety_ocr import decode_safety
import run_resident_v7_usb as v7


PHYSICAL_STAGE_ONE_ENABLED = True
GD01_SAFETY_PROGRAM = v7.ROOT / ".build/v7-gd01-safety/GD1SAFE.py"
GD01_SAFETY_SHA256 = "a916fceeda650a05202490bd504f40875a4175e80f425c9f30b89ffb0e581400"
STAGE_ZERO_LAST_HASH = "c10943ccf437735dce683d1b767f135758b64fd7f827556f185dc3db0d580e2d"
STAGE_ZERO_SCREEN_HASHES = {
    "stage_zero_gcres_ok": "1127cb02893483996832a44fd58d28419249bb8a8d0e914dc6956af0a9225945",
    "stage_zero_preflight_ok": "341136e8709c8f285502decc8b1206daf7e9d2372e079a8f8b11c73b23ea94a0",
    "stage_zero_writer_result": "4c7837be33282306b18247876b9fd80abe29d8c1419f2c8289234c4c4e3ff5ad",
    "stage_zero_postflight_observed": "af974d056765e367cf07fe5ee3c7140ff42b6aeabc76ce1feaaea09e1147943d",
}
STAGE_ZERO_EVENTS = (
    "session_bound", "gcres_probe_ok", "gdnext_probe_ok",
    "visible_backup_checked", "stage_zero_gcres_ok",
    "visible_backup_checked", "stage_zero_preflight_ok",
    "visible_backup_checked", "stage_zero_writer_started",
    "stage_zero_writer_result", "visible_backup_checked",
    "stage_zero_postflight_observed", "visible_backup_checked",
    "stage_zero_boundary_ok",
)


class StageOneDesktop(v7.DesktopUsb):
    """Keep the stage-zero adapter untouched and restrict this one to GD01."""

    def status_no_cleanup(self, phase: str) -> tuple[int, Path]:
        if phase not in ("preflight", "postflight"):
            raise RuntimeError("unknown stage-one status phase")
        path = self.run_program(v7.PACKAGE / "GDNEXT.py", "GDNEXT",
                                f"v7-stage1-{phase}-status")
        return decode(path), path

    def stage_one_no_cleanup(self, path: Path) -> tuple[str, Path]:
        result = self.run_program(path, "GD01", "v7-stage-one")
        self.native42(result)
        return "NATIVE 42", result

    def safety_no_cleanup(self) -> tuple[int, Path]:
        if (not GD01_SAFETY_PROGRAM.is_file() or
                v7.digest(GD01_SAFETY_PROGRAM.read_bytes()) != GD01_SAFETY_SHA256):
            raise RuntimeError("independent GD01 safety probe is absent or changed")
        path = self.run_program(GD01_SAFETY_PROGRAM, "GD1SAFE",
                                "v7-stage1-independent-safety")
        return decode_safety(path), path


class StageOne:
    def __init__(self, backend, journal: v7.Journal, parent: v7.Journal,
                 metadata: dict, *, parent_hash: str = STAGE_ZERO_LAST_HASH,
                 screen_hashes: dict[str, str] = STAGE_ZERO_SCREEN_HASHES,
                 identity: str = v7.DEVICE_IDENTITY_SHA256,
                 parent_identity: str = v7.DEVICE_IDENTITY_SHA256,
                 intent_path: Path | None = None):
        self.backend = backend
        self.journal = journal
        self.parent = parent
        self.metadata = metadata
        self.parent_hash = parent_hash
        self.screen_hashes = screen_hashes
        self.identity = identity
        self.parent_identity = parent_identity
        self.intent_path = (intent_path if intent_path is not None else
                            parent.path.parent / "v7-stage1-gd01-writer-intent.json")

    def claim_writer_intent(self, stage: dict) -> None:
        """Fail closed across stage-one journal deletion and process loss."""
        payload = {"event": "stage_one_writer_intent", "index": 1,
                   "parent_hash": self.parent_hash,
                   "package_sha256": v7.ZIP_SHA256,
                   "device_identity_sha256": self.identity,
                   "program_sha256": stage["program_sha256"]}
        try:
            descriptor = os.open(self.intent_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                                 0o600)
        except FileExistsError as exc:
            raise RuntimeError("durable GD01 writer intent exists; do not replay") from exc
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(json.dumps(payload, sort_keys=True) + "\n")
            stream.flush()
            os.fsync(stream.fileno())

    def require_stage_zero(self) -> None:
        rows = self.parent.events()
        if (len(rows) != len(STAGE_ZERO_EVENTS) or
                tuple(row.get("event") for row in rows) != STAGE_ZERO_EVENTS or
                rows[-1]["hash"] != self.parent_hash or
                rows[0].get("package_sha256") != v7.ZIP_SHA256 or
                rows[0].get("device_identity_sha256") != self.parent_identity or
                rows[8].get("index") != 0 or
                rows[8].get("program_sha256") !=
                self.metadata["by_index"][0]["program_sha256"] or
                rows[9].get("result") != "NATIVE 42" or
                rows[11].get("status") != 65 or
                rows[13].get("index") != 0 or rows[13].get("gdnext") != 65):
            raise RuntimeError("reviewed physical GD00 journal boundary differs")
        for row in rows:
            event = row["event"]
            if event not in self.screen_hashes:
                continue
            path = Path(row.get("screenshot", ""))
            expected = self.screen_hashes[event]
            if (row.get("sha256") != expected or not path.is_file() or
                    path.resolve().parent != self.parent.path.resolve().parent or
                    v7.digest(path.read_bytes()) != expected):
                raise RuntimeError(f"reviewed GD00 {event} screenshot differs")
        if decode(Path(rows[6]["screenshot"])) != 64 or \
                decode(Path(rows[11]["screenshot"])) != 65:
            raise RuntimeError("reviewed GD00 GDNEXT screenshots differ")

    def checked_screen(self, event: dict, expected: int) -> None:
        path = Path(event.get("screenshot", ""))
        if (event.get("status") != expected or not path.is_file() or
                path.resolve().parent != self.journal.path.resolve().parent or
                v7.digest(path.read_bytes()) != event.get("sha256") or
                (decode_safety(path) if event.get("event") ==
                 "stage_one_safety_observed" else decode(path)) != expected):
            raise RuntimeError("stage-one GDNEXT screenshot or status differs")

    def phase(self, phase: str) -> dict:
        if phase not in ("preflight", "safety", "write", "postflight"):
            raise RuntimeError("unknown stage-one phase")
        self.require_stage_zero()
        rows = self.journal.events()
        if rows and (rows[0].get("event") != "session_bound" or
                     rows[0].get("package_sha256") != v7.ZIP_SHA256 or
                     rows[0].get("device_identity_sha256") != self.identity):
            raise RuntimeError("stage-one journal belongs to a different session")
        bound = [r for r in rows if r["event"] == "stage_zero_bound"]
        if bound and (len(bound) != 1 or bound[0].get("parent_hash") != self.parent_hash):
            raise RuntimeError("stage-one journal has a different GD00 parent")
        if phase == "write" and any(r["event"] == "stage_one_writer_started" for r in rows):
            raise RuntimeError("stage-one writer cannot be retried")
        if phase == "write" and self.intent_path.exists():
            raise RuntimeError("durable GD01 writer intent exists; do not replay")
        if phase == "postflight" and any(r["event"] == "stage_one_boundary_ok" for r in rows):
            raise RuntimeError("stage-one postflight already completed")
        if phase in ("preflight", "safety") and any(
                r["event"] == "stage_one_writer_started" for r in rows):
            raise RuntimeError("stage-one writer already started")
        v7.checked_identity(self.backend.info(), self.identity)
        if not self.backend.verify_visible_backup((), self.metadata["wrappers"]):
            raise RuntimeError("13 visible Archive exports differ")
        if self.backend.ram_python_names():
            raise RuntimeError("RAM Python directory is not empty; clean prior program manually")
        if not rows:
            self.journal.bind(self.identity)
            self.journal.record("stage_zero_bound", parent_hash=self.parent_hash)
        self.journal.record("visible_backup_checked", count=13, phase=phase)
        stage = self.metadata["by_index"][1]
        path = v7.checked_path(v7.PACKAGE, stage["program"], r"stage-01-data\.py")
        if phase == "preflight":
            status, screen = self.backend.status_no_cleanup("preflight")
            if status != 65:
                raise RuntimeError(f"stage-one preflight needs GDNEXT 65, got {status}")
            self.journal.record("stage_one_preflight_ok", status=status,
                                screenshot=str(screen), sha256=v7.digest(screen.read_bytes()),
                                at_utc=datetime.now(timezone.utc).timestamp())
            return {"state": "awaiting_manual_GDNEXT_cleanup", "next": "safety",
                    "stage": 1, "flash_writer_used": False}
        preflight = next((r for r in reversed(rows)
                          if r["event"] == "stage_one_preflight_ok"), None)
        if preflight is None:
            raise RuntimeError("stage-one write needs a GDNEXT 65 preflight")
        self.checked_screen(preflight, 65)
        if phase == "safety":
            status, screen = self.backend.safety_no_cleanup()
            self.journal.record("stage_one_safety_observed", status=status,
                                screenshot=str(screen), sha256=v7.digest(screen.read_bytes()),
                                at_utc=datetime.now(timezone.utc).timestamp())
            if status != 42:
                raise RuntimeError(f"independent GD01 safety needs erased target 42, got {status}")
            return {"state": "awaiting_manual_GD1SAFE_cleanup", "next": "write",
                    "stage": 1, "flash_writer_used": False}
        if phase == "write":
            age = datetime.now(timezone.utc).timestamp() - preflight["at_utc"]
            if not 0 <= age <= 300:
                raise RuntimeError("stage-one preflight is older than five minutes")
            safety = next((r for r in reversed(rows)
                           if r["event"] == "stage_one_safety_observed"), None)
            if safety is None:
                raise RuntimeError("stage-one write needs a fresh independent GD01 safety screen")
            self.checked_screen(safety, 42)
            age = datetime.now(timezone.utc).timestamp() - safety["at_utc"]
            if not 0 <= age <= 300 or safety["at_utc"] < preflight["at_utc"]:
                raise RuntimeError("independent GD01 safety screen is stale")
            self.claim_writer_intent(stage)
            self.journal.record("stage_one_writer_started", index=1,
                                program_sha256=stage["program_sha256"])
            try:
                result, screen = self.backend.stage_one_no_cleanup(path)
            except Exception as exc:
                self.journal.record("stage_one_writer_ambiguous", error=str(exc))
                raise RuntimeError("stage-one result ambiguous; do not retry writer") from exc
            if result != "NATIVE 42":
                raise RuntimeError("stage-one result differed from NATIVE 42")
            self.journal.record("stage_one_writer_result", result=result,
                                screenshot=str(screen), sha256=v7.digest(screen.read_bytes()))
            return {"state": "awaiting_manual_GD01_cleanup", "next": "postflight",
                    "stage": 1, "flash_writer_used": True}
        result = next((r for r in reversed(rows)
                       if r["event"] == "stage_one_writer_result"), None)
        if result is None:
            raise RuntimeError("postflight needs a confirmed GD01 NATIVE 42 result")
        screen = Path(result.get("screenshot", ""))
        if (result.get("result") != "NATIVE 42" or not screen.is_file() or
                screen.resolve().parent != self.journal.path.resolve().parent or
                v7.digest(screen.read_bytes()) != result.get("sha256")):
            raise RuntimeError("stage-one writer result screenshot differs")
        status, screen = self.backend.status_no_cleanup("postflight")
        self.journal.record("stage_one_postflight_observed", status=status,
                            screenshot=str(screen), sha256=v7.digest(screen.read_bytes()))
        if status != 66:
            raise RuntimeError(f"stage-one postflight needs GDNEXT 66, got {status}")
        if not self.backend.verify_visible_backup((), self.metadata["wrappers"]):
            raise RuntimeError("13 visible Archive exports differ after GD01")
        self.journal.record("stage_one_boundary_ok", index=1, gdnext=66)
        return {"state": "stage_one_complete", "stage": 1, "GDNEXT": 66,
                "RAM_program_left_for_manual_cleanup": True}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("preflight", "safety", "write", "postflight"))
    parser.add_argument("--port")
    parser.add_argument("--journal-dir", type=Path)
    args = parser.parse_args()
    metadata = v7.package()
    if args.phase:
        if not PHYSICAL_STAGE_ONE_ENABLED:
            parser.error("physical GD01 remains disabled pending independent review")
        if not args.port or not args.journal_dir or \
                args.journal_dir.resolve() != v7.PHYSICAL_PROBE_DIR.resolve():
            parser.error("GD01 requires the reviewed COM4 journal directory and explicit port")
        directory = args.journal_dir.resolve()
        with v7.stage_lock(directory):
            runner = StageOne(StageOneDesktop(args.port, directory),
                              v7.Journal(directory / "v7-stage1.jsonl"),
                              v7.Journal(directory / "v7-probe.jsonl"), metadata)
            print(json.dumps(runner.phase(args.phase), indent=2))
        return
    if args.port or args.journal_dir:
        parser.error("--port and --journal-dir require --phase")
    print(json.dumps({"mode": "offline stage-one package check",
                      "GD01_sha256": metadata["by_index"][1]["program_sha256"],
                      "parent_journal_hash": STAGE_ZERO_LAST_HASH,
                      "physical_stage_one_enabled": PHYSICAL_STAGE_ONE_ENABLED}, indent=2))


if __name__ == "__main__":
    main()
