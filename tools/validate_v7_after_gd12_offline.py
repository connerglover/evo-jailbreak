"""GD13 concrete guest plus fake refusal controls for stage-indexed runner."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import time

from audit_launcher_registry import ROOT
from validate_resident_v7_desktop_guest import GuestDesktop, PERSISTENT, SIGNED
import run_gd11_recovery_candidate as original
import run_gd11_recovery_physical_candidate as recovery
import run_v7_after_gd12_offline as continuation
import run_resident_v7_usb as v7


SOURCE = ROOT / ".build/gd12-entry-guest-qq842552/evidence/working.flash"
SOURCE_SHA256 = "a06b030d5913599d0c0434b6c2e44671621433a03a3ee3b33eaff5ed1a5b2dca"


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


class GuestStageBackend(continuation.StageBackend, GuestDesktop):
    """Concrete adapter logic with only guest USB, keys, screens, and flash."""

    def __init__(self, evidence: Path, index: int, package: dict, source: Path):
        GuestDesktop.__init__(self, evidence, source)
        self.index = index
        self.package = package

    def call(self, *args: str) -> str:
        return GuestDesktop.call(self, *args)

    def info(self) -> str:
        return (original.BACKUP / "before-info.txt").read_text(encoding="utf-8")

    def screenshot(self, path: Path):
        return v7.DesktopUsb.screenshot(self, path)

    def writer(self):
        if self.port != "GUEST-ONLY":
            raise RuntimeError("GD13 guest writer refuses physical port")
        return self._capture(f"GD{self.index:02d}", self.package["writer"],
                             self.package["writer_sha256"], continuation.native_result)


class FakeStageBackend:
    def __init__(self, evidence: Path, index: int, package: dict,
                 screens: dict[str, Path], *, status: int | None = None,
                 block: int = 42, backup: int = 13, changed_backup: bool = False,
                 stale: bool = False, ambiguous: bool = False,
                 identity: str = original.IDENTITY):
        self.evidence = evidence
        self.index = index
        self.package = package
        self.screens = screens
        self.status = status
        self.block = block
        self.backup = backup
        self.changed_backup = changed_backup
        self.stale = stale
        self.ambiguous = ambiguous
        self.identity = identity
        self.port = None
        self.ram = []
        self.status_calls = 0
        self.backups = 0
        self.writes = 0

    def identity_sha256(self):
        return self.identity

    def ram_python_names(self):
        return self.ram[:]

    def backup_count(self):
        self.backups += 1
        return 12 if self.changed_backup and self.backups == 2 else self.backup

    def capture(self, name, value, program, source):
        label = f"gd13-fake-{name.lower()}-{time.time_ns()}"
        screen = self.evidence / f"{label}-result.png"
        shutil.copyfile(source, screen)
        with (self.evidence / "events.jsonl").open("a", encoding="utf-8") as stream:
            for row in ({"event": "before_transfer", "label": label,
                         "sha256": program},
                        {"event": "before_run", "label": label},
                        {"event": "result_captured", "label": label,
                         "screenshot": str(screen),
                         "sha256": continuation.digest(screen)}):
                stream.write(json.dumps(row) + "\n")
        self.ram = [name]
        return recovery.Observation(name, value, program, str(screen),
                                    continuation.digest(screen),
                                    time.time() - (301 if self.stale else 0), True, True)

    def observe(self, name):
        if name == "GDNEXT":
            self.status_calls += 1
            value = (self.status if self.status is not None else self.index + 64) \
                if self.status_calls == 1 else self.index + 65
            source = self.screens["status_pre" if self.status_calls == 1 else "status_post"]
            return self.capture(name, value, original.GDNEXT_PROGRAM, source)
        if name == f"GDBK{self.index:02d}":
            return self.capture(name, self.block, self.package["probe_sha256"],
                                self.screens["block"])
        raise RuntimeError("unknown fake probe")

    def cleanup(self, name):
        if self.ram != [name]:
            raise RuntimeError("fake RAM cleanup differs")
        self.ram.clear()

    def writer(self):
        self.writes += 1
        if self.ambiguous:
            raise TimeoutError("ambiguous fake GD13 writer")
        return self.capture(f"GD{self.index:02d}", 42,
                            self.package["writer_sha256"], self.screens["writer"])


def main() -> dict:
    if continuation.PHYSICAL_CONTINUATION_ENABLED:
        raise RuntimeError("stage-indexed physical continuation unexpectedly enabled")
    source = SOURCE.read_bytes()
    if digest(source) != SOURCE_SHA256:
        raise RuntimeError("post-GD12 guest source flash differs")
    parent_before = continuation.digest(continuation.GD12_BOUNDARY)
    original_before = original.verify_static()
    item = v7.package()["by_index"][13]
    target = 16 + int(item["target_vma"], 16)
    wanted = (v7.PACKAGE / "GCFIXD.data.bin").read_bytes()[13 * 256:14 * 256]
    if source[target:target + 256] != b"\xff" * 256 or digest(wanted) != item["content_sha256"]:
        raise RuntimeError("GD13 target is not the packaged erased block")
    base = Path(tempfile.mkdtemp(prefix="v7-after-gd12-offline-", dir=ROOT / ".build"))
    fixture = base / "source.flash"
    fixture.write_bytes(source)
    used = []

    def factory(evidence: Path, index: int, package: dict):
        backend = GuestStageBackend(evidence, index, package, fixture)
        used.append(backend)
        return backend

    success = base / "success"
    result = continuation.run_stage(13, success, factory)
    backend = used[0]
    after = backend.flash.read_bytes()
    if (result.get("GDNEXT") != 78 or
            after[target:target + 256] != wanted or
            after[PERSISTENT.start:target] != source[PERSISTENT.start:target] or
            after[target + 256:PERSISTENT.stop] != source[target + 256:PERSISTENT.stop] or
            after[SIGNED] != source[SIGNED] or backend.ram_python_names() or
            not (success / "claim.json").is_file() or
            not (success / "boundary.json").is_file() or
            not all(op in backend.operations for op in
                    ("--list-files", "--keys", "--key", "--screenshot", "--delete-file"))):
        raise RuntimeError("GD13 guest flash or transport boundary differs")
    rows = [*result["preflight"], result["writer_result"], result["postflight"]]
    screens = {key: Path(row["screen"]) for key, row in zip(
        ("status_pre", "block", "writer", "status_post"), rows)}
    def rejected(label: str, **options) -> FakeStageBackend:
        used_fake = []
        def fake_factory(evidence, index, package):
            value = FakeStageBackend(evidence, index, package, screens, **options)
            used_fake.append(value)
            return value
        try:
            continuation.run_stage(13, base / label, fake_factory)
        except (RuntimeError, TimeoutError):
            pass
        else:
            raise RuntimeError(f"{label} was accepted")
        return used_fake[0] if used_fake else None

    for label, options in (("wrong-status", {"status": 76}),
                           ("wrong-block", {"block": 43}),
                           ("wrong-backup", {"backup": 12}),
                           ("changed-backup", {"changed_backup": True}),
                           ("stale", {"stale": True}),
                           ("wrong-device", {"identity": "0" * 64})):
        trial = rejected(label, **options)
        if trial and trial.writes:
            raise RuntimeError(f"{label} reached GD13 writer")
    ambiguous = rejected("ambiguous", ambiguous=True)
    if ambiguous.writes != 1 or not (base / "ambiguous" / "claim.json").is_file() or \
            (base / "ambiguous" / "boundary.json").exists():
        raise RuntimeError("ambiguous GD13 result lost its one-use claim")
    try:
        continuation.run_stage(13, success, factory)
    except RuntimeError as exc:
        if "new disposable" not in str(exc):
            raise RuntimeError("GD13 replay refused for another reason") from exc
    else:
        raise RuntimeError("GD13 output replay was accepted")
    try:
        continuation.reviewed_parent(14)
    except RuntimeError as exc:
        if "not reviewed/pinned" not in str(exc):
            raise RuntimeError("GD14 parent refused for another reason") from exc
    else:
        raise RuntimeError("GD14 ran without a reviewed GD13 certificate")
    if (continuation.digest(continuation.GD12_BOUNDARY) != parent_before or
            original.verify_static() != original_before):
        raise RuntimeError("physical GD12 or original GD11 evidence changed")
    summary = {"scope": "GD13 disposable guest and fake controls; no COM4",
               "GDNEXT_pre": 77, "GDBK13": 42, "NATIVE": 42,
               "GDNEXT_post": 78, "backup_exports": 13,
               "persistent_delta": "exactly GD13 256-byte block",
               "signed_region_unchanged": True,
               "wrong_preflight_backup_identity_stale_refused": True,
               "ambiguous_intent_preserved": True,
               "GD14_requires_new_parent_pin": True,
               "guest_limits": ["device info and 13 exports use pinned guest fixture",
                                "RAM deletion is modeled by guest bridge",
                                "physical serial timing is untested"],
               "evidence_dir": str(success / "evidence")}
    (base / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                        encoding="utf-8")
    return summary


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
