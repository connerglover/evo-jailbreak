"""Offline injected-backend controls for disabled physical GD12 candidate."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import tempfile
import time

from audit_launcher_registry import ROOT
from resident_block_ocr import decode_block
from resident_status_ocr import decode as decode_status
from validate_gd11_recovery_writer import native_result
import run_gd11_recovery_candidate as original
import run_gd11_recovery_physical_candidate as recovery
import run_gd12_from_recovery_candidate as candidate
import run_gd12_offline_candidate as artifacts


GUEST = ROOT / ".build/gd12-continuation-guest-o671vb4l/success"


def one_result(prefix: str) -> Path:
    rows = list(GUEST.glob(prefix + "*-result.png"))
    if len(rows) != 1:
        raise RuntimeError(f"saved GD12 guest {prefix} screenshot missing")
    return rows[0]


STATUS76 = one_result("gd12-pre-status-")
BLOCK42 = one_result("gd12-pre-block-")
WRITER42 = one_result("gd12-writer-")
STATUS77 = one_result("gd12-post-status-")


class Fake:
    def __init__(self, evidence: Path, *, status: int = 76, block: int = 42,
                 backup: int = 13, changed_backup: bool = False,
                 stale: bool = False, missing_run: bool = False,
                 bad_screen: bool = False, ambiguous: bool = False,
                 extra_event: bool = False,
                 identity: str = original.IDENTITY):
        self.evidence = evidence
        self.status = status
        self.block = block
        self.backup_value = backup
        self.changed_backup = changed_backup
        self.stale = stale
        self.missing_run = missing_run
        self.bad_screen = bad_screen
        self.ambiguous = ambiguous
        self.extra_event = extra_event
        self.identity = identity
        self.ram = []
        self.backups = 0
        self.status_calls = 0
        self.writes = 0

    def identity_sha256(self) -> str:
        return self.identity

    def ram_python_names(self) -> list[str]:
        return self.ram[:]

    def backup_count(self) -> int:
        self.backups += 1
        return 12 if self.changed_backup and self.backups == 2 else self.backup_value

    def capture(self, name: str, value: int, source: Path,
                program: str) -> recovery.Observation:
        label = f"gd12-fake-{name.lower()}-{time.time_ns()}"
        screen = self.evidence / f"{label}-result.png"
        shutil.copyfile(source, screen)
        rows = [{"event": "before_transfer", "label": label,
                 "sha256": program},
                {"event": "before_run", "label": label},
                {"event": "result_captured", "label": label,
                 "screenshot": str(screen), "sha256": candidate.digest(screen)}]
        with (self.evidence / "events.jsonl").open("a", encoding="utf-8") as stream:
            for row in rows:
                stream.write(json.dumps(row) + "\n")
            if self.extra_event:
                stream.write(json.dumps({"event": "before_run",
                                         "label": "unexpected-replay"}) + "\n")
        self.ram = [name]
        return recovery.Observation(name, value, program, str(screen),
                                    "0" * 64 if self.bad_screen else candidate.digest(screen),
                                    time.time() - (301 if self.stale else 0),
                                    not self.missing_run, True)

    def observe(self, name: str) -> recovery.Observation:
        if name == "GDBK12":
            return self.capture(name, self.block, BLOCK42, artifacts.PROBE_SHA256)
        self.status_calls += 1
        return self.capture(name, self.status if self.status_calls == 1 else 77,
                            STATUS76 if self.status_calls == 1 else STATUS77,
                            original.GDNEXT_PROGRAM)

    def cleanup(self, name: str) -> None:
        if self.ram != [name]:
            raise RuntimeError("fake RAM cleanup boundary differs")
        self.ram.clear()

    def writer(self, program: Path) -> recovery.Observation:
        self.writes += 1
        if program != artifacts.WRITER or candidate.digest(program) != artifacts.WRITER_SHA256:
            raise RuntimeError("fake writer path/hash differs")
        if self.ambiguous:
            raise TimeoutError("ambiguous fake GD12 writer")
        return self.capture("GD12", 42, WRITER42, artifacts.WRITER_SHA256)


def main() -> dict:
    if not candidate.PHYSICAL_GD12_ENABLED:
        raise RuntimeError("GD12 physical writer flag is not armed")
    if (decode_status(STATUS76) != 76 or decode_block(BLOCK42) != 42 or
            native_result(WRITER42) != 42 or decode_status(STATUS77) != 77):
        raise RuntimeError("saved disposable GD12 guest screens changed")
    parent_before = candidate.digest(recovery.CERTIFICATE)
    original_before = original.verify_static()
    with tempfile.TemporaryDirectory(prefix="gd12-recovery-candidate-",
                                     dir=ROOT / ".build") as name:
        base = Path(name)

        def paths(label: str):
            folder = base / label
            return (folder / "claim.json", folder / "boundary.json",
                    folder / "evidence")

        def execute(label: str, fake: Fake, *, parent=recovery.CERTIFICATE):
            claim, boundary, evidence = paths(label)
            return candidate.run_injected(fake, claim=claim, boundary=boundary,
                                          evidence=evidence,
                                          parent_certificate=parent,
                                          fake_fixture=True)

        def test(label: str, **options) -> Fake:
            fake = Fake(paths(label)[2], **options)
            try:
                execute(label, fake)
            except (RuntimeError, TimeoutError):
                pass
            else:
                raise RuntimeError(f"{label} unexpectedly completed GD12")
            return fake

        positive = Fake(paths("success")[2])
        result = execute("success", positive)
        if (result.get("GDNEXT") != 77 or positive.writes != 1 or
                positive.backups != 3 or not paths("success")[0].is_file() or
                not paths("success")[1].is_file()):
            raise RuntimeError("fake GD12 continuation did not complete")
        replay = Fake(paths("success")[2])
        try:
            execute("success", replay)
        except RuntimeError:
            pass
        else:
            raise RuntimeError("GD12 one-use replay was accepted")
        if replay.writes:
            raise RuntimeError("GD12 replay reached writer")
        for label, options in (
                ("wrong-status", {"status": 75}),
                ("wrong-block", {"block": 43}),
                ("wrong-backup", {"backup": 12}),
                ("changed-backup", {"changed_backup": True}),
                ("stale-probe", {"stale": True}),
                ("missing-run", {"missing_run": True}),
                ("extra-event", {"extra_event": True}),
                ("bad-screen", {"bad_screen": True}),
                ("wrong-device", {"identity": "0" * 64})):
            if test(label, **options).writes:
                raise RuntimeError(f"{label} reached GD12 writer")
        ambiguous = test("ambiguous-writer", ambiguous=True)
        if ambiguous.writes != 1 or not paths("ambiguous-writer")[0].is_file() or \
                paths("ambiguous-writer")[1].exists():
            raise RuntimeError("ambiguous GD12 writer lost its one-use intent")
        prior_claim, _, _ = paths("prior-intent")
        prior_claim.parent.mkdir()
        prior_claim.write_text("claimed", encoding="utf-8")
        if test("prior-intent").writes:
            raise RuntimeError("prior GD12 intent reached writer")
        forged = json.loads(recovery.CERTIFICATE.read_text(encoding="utf-8"))
        forged["package_sha256"] = "0" * 64
        forged_path = base / "forged-parent.json"
        forged_path.write_text(json.dumps(forged), encoding="utf-8")
        fake = Fake(paths("forged-parent")[2])
        try:
            execute("forged-parent", fake, parent=forged_path)
        except RuntimeError:
            pass
        else:
            raise RuntimeError("forged parent reached GD12")
        if fake.writes:
            raise RuntimeError("forged parent reached writer")
        try:
            candidate.run_injected(Fake(base / "physical-refusal"))
        except RuntimeError as exc:
            if "exclusive one-use entry claim" not in str(exc):
                raise RuntimeError("physical path refused for another reason") from exc
        else:
            raise RuntimeError("physical GD12 candidate was enabled")
    if (candidate.digest(recovery.CERTIFICATE) != parent_before or
            original.verify_static() != original_before):
        raise RuntimeError("GD11 recovery certificate or original journal changed")
    return {"scope": "offline fake backend with saved GD12 guest screens",
            "physical_GD12_enabled": True,
            "success": {"GDNEXT_pre": 76, "GDBK12_pre": 42,
                        "NATIVE": 42, "GDNEXT_post": 77,
                        "archive_exports": 13},
            "wrong_parent_probe_backup_identity_intent_replay_refused": True,
            "ambiguous_writer_intent_preserved": True,
            "original_GD11_evidence_unchanged": True}


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
