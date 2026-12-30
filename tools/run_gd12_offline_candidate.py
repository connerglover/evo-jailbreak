"""Offline GD12 continuation model after a distinct GD11 recovery boundary.

This has no USB adapter or physical CLI. The only accepted backend is the
disposable FakeBackend below. Its writer records a model call, not flash I/O.
The packaged GD12 writer and source-derived GDBK12 hashes are checked, but
actual GD12 execution and GDNEXT77 remain separate emulator/hardware gates.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import shutil
import time

from audit_launcher_registry import ROOT
from resident_block_ocr import decode_block
from resident_status_ocr import decode as decode_status
from run_gd11_recovery_physical_candidate import create_once
import run_gd11_recovery_candidate as gd11
import run_resident_v7_usb as v7
from validate_gd12_recovery_parent import validate as validate_parent


STAGE = 12
PROBE = ROOT / ".build/v7-next-block-probe-12-offline/GDBK12.py"
PROBE_MANIFEST = PROBE.parent / "manifest.json"
PROBE_SHA256 = "ec112c91d392cba338d22480e4cf8597e6a655d6a712d88d6374811f4a980ff8"
WRITER = v7.PACKAGE / "stage-12-data.py"
WRITER_SHA256 = "dfcde05a5714b2e31d65832b9f2f9647a0ae3e3263d11d10b24cd4afb2840579"
MAX_PROBE_AGE = 300
INTENT_NAME = "GD12-offline-one-use-intent.json"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def checked_artifacts() -> dict:
    metadata = v7.package()
    stage = metadata["by_index"].get(STAGE)
    if (stage is None or stage.get("label") != "data" or
            stage.get("program_sha256") != WRITER_SHA256 or
            not WRITER.is_file() or digest(WRITER) != WRITER_SHA256 or
            not PROBE.is_file() or digest(PROBE) != PROBE_SHA256 or
            not PROBE_MANIFEST.is_file()):
        raise RuntimeError("packaged GD12 writer or GDBK12 probe differs")
    probe = json.loads(PROBE_MANIFEST.read_text(encoding="utf-8"))
    if (probe.get("stage") != STAGE or
            probe.get("program_sha256") != PROBE_SHA256 or
            probe.get("target_sha256") != stage["content_sha256"] or
            digest(v7.PACKAGE / "GDNEXT.py") != gd11.GDNEXT_PROGRAM):
        raise RuntimeError("GD12 probe is not bound to packaged stage 12")
    return {"stage": STAGE, "writer_sha256": WRITER_SHA256,
            "block_probe_sha256": PROBE_SHA256,
            "status_probe_sha256": gd11.GDNEXT_PROGRAM}


@dataclass(frozen=True)
class Observation:
    name: str
    value: int
    program_sha256: str
    screen: Path
    screen_sha256: str
    captured_at: float


def checked_observation(value: Observation, name: str, expected: int,
                        program: str, now: float) -> None:
    if (value.name != name or value.value != expected or
            value.program_sha256 != program or
            not value.screen.is_file() or digest(value.screen) != value.screen_sha256 or
            not 0 <= now - value.captured_at <= MAX_PROBE_AGE):
        raise RuntimeError(f"fresh {name}={expected} evidence differs")
    decoded = decode_block(value.screen) if name == "GDBK12" else decode_status(value.screen)
    if decoded != expected:
        raise RuntimeError(f"{name} screenshot OCR differs")


def checked_backup(value: dict[str, str]) -> dict[str, str]:
    if (not isinstance(value, dict) or len(value) != 13 or
            any(not isinstance(name, str) or not name or
                not isinstance(sha, str) or len(sha) != 64 or
                any(ch not in "0123456789abcdef" for ch in sha)
                for name, sha in value.items())):
        raise RuntimeError("13-entry Archive backup manifest differs")
    return value


class FakeBackend:
    """Disposable model: screenshots are guest fixtures; writer does no I/O."""

    def __init__(self, folder: Path, identity: str, status76: Path, block42: Path,
                 backup: dict[str, str], *, second_backup: dict[str, str] | None = None,
                 wrong_block: bool = False, wrong_status: bool = False,
                 stale_probe: bool = False):
        self.folder = folder
        self.identity = identity
        self.status76 = status76
        self.block42 = block42
        self.backup_manifest = backup
        self.second_backup = second_backup
        self.wrong_block = wrong_block
        self.wrong_status = wrong_status
        self.stale_probe = stale_probe
        self.backups = 0
        self.writes = 0

    def identity_sha256(self) -> str:
        return self.identity

    def backup(self) -> dict[str, str]:
        self.backups += 1
        return dict(self.second_backup if self.backups > 1 and
                    self.second_backup is not None else self.backup_manifest)

    def probe(self, name: str) -> Observation:
        source = self.status76 if name == "GDNEXT" else self.block42
        screen = self.folder / f"{name}-{time.time_ns()}.png"
        shutil.copyfile(source, screen)
        value = (75 if self.wrong_status else 76) if name == "GDNEXT" else (
            43 if self.wrong_block else 42)
        program = gd11.GDNEXT_PROGRAM if name == "GDNEXT" else PROBE_SHA256
        at = time.time() - (MAX_PROBE_AGE + 1 if self.stale_probe else 0)
        return Observation(name, value, program, screen, digest(screen), at)

    def writer(self, program: Path) -> str:
        if program != WRITER or digest(program) != WRITER_SHA256:
            raise RuntimeError("GD12 writer artifact differs")
        self.writes += 1
        return "NATIVE 42"


def run_offline(backend: FakeBackend, output: Path, *, parent_certificate: Path,
                parent_claim: Path, parent_evidence: Path) -> dict:
    if type(backend) is not FakeBackend:
        raise RuntimeError("GD12 continuation only accepts disposable fake backend")
    artifacts = checked_artifacts()
    parent = validate_parent(parent_certificate, parent_claim,
                             fake_fixture=True, fake_evidence_dir=parent_evidence)
    if output.exists():
        raise RuntimeError("GD12 output already exists; inspect one-use intent")
    if backend.identity_sha256() != parent["device_identity_sha256"]:
        raise RuntimeError("GD12 device differs from recovered GD11 parent")
    output.mkdir(parents=True, exist_ok=False)
    first_backup = checked_backup(backend.backup())
    status = backend.probe("GDNEXT")
    checked_observation(status, "GDNEXT", 76, gd11.GDNEXT_PROGRAM, time.time())
    block = backend.probe("GDBK12")
    checked_observation(block, "GDBK12", 42, PROBE_SHA256, time.time())
    if block.captured_at < status.captured_at:
        raise RuntimeError("GDBK12 predates GDNEXT76")
    if checked_backup(backend.backup()) != first_backup:
        raise RuntimeError("Archive backup differs before GD12 writer")
    if backend.identity_sha256() != parent["device_identity_sha256"]:
        raise RuntimeError("device identity changed before GD12 writer")
    checked_observation(status, "GDNEXT", 76, gd11.GDNEXT_PROGRAM, time.time())
    checked_observation(block, "GDBK12", 42, PROBE_SHA256, time.time())
    if (validate_parent(parent_certificate, parent_claim, fake_fixture=True,
                        fake_evidence_dir=parent_evidence)["parent_certificate_sha256"] !=
            parent["parent_certificate_sha256"]):
        raise RuntimeError("GD11 recovery parent changed before GD12 writer")
    intent = output / INTENT_NAME
    create_once(intent, {"kind": "GD12_offline_one_use_intent_v1",
                         "parent_certificate_sha256": parent["parent_certificate_sha256"],
                         "identity_sha256": parent["device_identity_sha256"],
                         "package_sha256": parent["package_sha256"],
                         "artifacts": artifacts,
                         "GDNEXT76_screen_sha256": status.screen_sha256,
                         "GDBK12_42_screen_sha256": block.screen_sha256,
                         "backup_manifest": first_backup})
    result = backend.writer(WRITER)
    if result != "NATIVE 42":
        raise RuntimeError("GD12 model writer did not report NATIVE 42")
    return {"scope": "offline fake backend only; no COM4 or flash write",
            "parent_certificate_sha256": parent["parent_certificate_sha256"],
            "GDNEXT_preflight": 76, "GDBK12_preflight": 42,
            "backup_entries": 13, "writer_model_result": result,
            "intent_sha256": digest(intent),
            "postflight": "pending independent GDNEXT77 emulator/physical proof"}
