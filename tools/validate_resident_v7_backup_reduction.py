"""Fail-closed controls for the two-pass v7 block backup gate.

Uses pinned screenshots from a prior disposable GD02 guest run. No USB port or
emulator process is opened by this fast controller test.
"""

from __future__ import annotations

from datetime import datetime as RealDateTime, timedelta
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT
from build_resident_v7_block_probe import build
from resident_block_ocr import decode_block
from resident_status_ocr import decode as decode_status
from validate_resident_v7_controller import INFO, IDENTITY
from run_resident_v7_guest_batch import PARENT, PARENT_HASH, digest
import run_resident_v7_next_guest as next_guest
import run_resident_v7_usb as v7


EVIDENCE = ROOT / ".build/v7-guest-batch-reserve-h85rsxrp/GD02/GD02.jsonl"


def expect_failure(action, message: str) -> None:
    try:
        action()
    except (RuntimeError, TimeoutError) as exc:
        if message not in str(exc):
            raise AssertionError(f"expected {message!r}; got {exc!r}") from exc
    else:
        raise AssertionError(f"expected refusal containing {message!r}")


class Backend:
    def __init__(self, output: Path, screenshots: dict[str, Path],
                 backup_outcomes: list[bool | Exception], *, expire: bool = False,
                 corrupt_screen: str | None = None):
        self.output = output
        self.screenshots = screenshots
        self.backup_outcomes = backup_outcomes
        self.backups = 0
        self.writers = 0
        self.identity_checks = 0
        self.ram_checks = 0
        self.expire = expire
        self.corrupt_screen = corrupt_screen

    def info(self) -> str:
        self.identity_checks += 1
        return INFO

    def ram_python_names(self) -> list[str]:
        self.ram_checks += 1
        return []

    def verify_visible_backup(self, extra, manifest) -> bool:
        if extra != ():
            raise RuntimeError("unexpected wrapper prefix")
        self.backups += 1
        if self.backups > len(self.backup_outcomes):
            raise RuntimeError("unexpected full backup pass")
        outcome = self.backup_outcomes[self.backups - 1]
        if isinstance(outcome, Exception):
            raise outcome
        if self.expire and self.backups == 1:
            class ExpiredClock:
                @staticmethod
                def now(tz):
                    return RealDateTime.now(tz) + timedelta(seconds=301)
            next_guest.datetime = ExpiredClock
        if self.corrupt_screen and self.backups == 1:
            (self.output / f"{self.corrupt_screen}.png").write_bytes(b"changed during export")
        return outcome

    def screenshot(self, name: str) -> Path:
        path = self.output / f"{name}.png"
        if path.exists():
            raise RuntimeError("duplicate test screenshot path")
        shutil.copyfile(self.screenshots[name], path)
        return path

    def status_no_cleanup(self, index: int, phase: str):
        path = self.screenshot(phase)
        return decode_status(path), path

    def block_no_cleanup(self, index: int, probe: Path):
        path = self.screenshot("safety")
        return decode_block(path), path

    def stage_no_cleanup(self, index: int, program: Path):
        self.writers += 1
        return "NATIVE 42", self.screenshot("writer")


def run_case(output: Path, metadata: dict, probe: dict,
             screens: dict[str, Path], outcomes: list[bool | Exception],
             failure: str | None, *, expire: bool = False,
             corrupt_screen: str | None = None) -> tuple[Backend, next_guest.BlockController]:
    output.mkdir()
    backend = Backend(output, screens, outcomes, expire=expire,
                      corrupt_screen=corrupt_screen)
    controller = next_guest.BlockController(2, backend,
        v7.Journal(output / "GD02.jsonl"), v7.Journal(PARENT), PARENT_HASH,
        metadata, probe, identity=IDENTITY)
    controller.phase("preflight")
    controller.phase("safety")
    if (backend.backups != 0 or backend.writers != 0 or
            backend.identity_checks != 2 or backend.ram_checks != 2):
        raise RuntimeError("read-only phases lost identity/RAM gates or used a writer")
    if failure in ("partial", "changed", "expired", "tampered"):
        try:
            expect_failure(lambda: controller.phase("write"),
                           "partial" if failure == "partial" else
                           "expired during backup" if failure == "expired" else
                           "saved block boundary screenshot differs" if
                           failure == "tampered" else
                           "exports differ before block write")
        finally:
            next_guest.datetime = RealDateTime
        if controller.intent.exists() or backend.writers:
            raise RuntimeError("writer started before complete matching backup")
        return backend, controller
    controller.phase("write")
    if backend.backups != 1 or backend.writers != 1 or not controller.intent.exists():
        raise RuntimeError("writer did not follow one full backup and intent")
    if failure == "postwrite":
        expect_failure(lambda: controller.phase("postflight"),
                       "exports differ after block write")
        if controller.journal.has("block_boundary_ok") or backend.backups != 2:
            raise RuntimeError("postwrite backup mismatch completed boundary")
        expect_failure(lambda: controller.phase("postflight"),
                       "manual review required")
        if backend.backups != 2:
            raise RuntimeError("postwrite mismatch unexpectedly retried exports")
        return backend, controller
    boundary = controller.phase("postflight")
    if boundary["GDNEXT"] != 67 or backend.backups != 2:
        raise RuntimeError("successful stage did not use exactly two backup passes")
    return backend, controller


def main() -> dict:
    source = v7.Journal(EVIDENCE).events()
    wanted = {"block_preflight_ok": "preflight",
              "block_safety_observed": "safety",
              "block_writer_result": "writer",
              "block_postflight_observed": "postflight"}
    screens = {}
    for row in source:
        name = wanted.get(row["event"])
        if name:
            path = Path(row["screenshot"])
            if digest(path.read_bytes()) != row["sha256"]:
                raise RuntimeError("source guest screenshot differs")
            screens[name] = path
    if set(screens) != set(wanted.values()):
        raise RuntimeError("guest status/probe/result screenshot missing")
    output = Path(tempfile.mkdtemp(prefix="v7-backup-reduction-", dir=ROOT / ".build"))
    metadata = v7.package()
    probe = build(2, output / "probe")
    partial, _ = run_case(output / "partial", metadata, probe, screens,
                          [TimeoutError("partial 5/13 exports")], "partial")
    changed, _ = run_case(output / "changed", metadata, probe, screens,
                          [False], "changed")
    expired, _ = run_case(output / "expired", metadata, probe, screens,
                          [True], "expired", expire=True)
    tampered_preflight, _ = run_case(output / "tampered-preflight", metadata,
                          probe, screens, [True], "tampered",
                          corrupt_screen="preflight")
    tampered_safety, _ = run_case(output / "tampered-safety", metadata,
                          probe, screens, [True], "tampered",
                          corrupt_screen="safety")
    postwrite, _ = run_case(output / "postwrite", metadata, probe, screens,
                            [True, False], "postwrite")
    success, _ = run_case(output / "success", metadata, probe, screens,
                          [True, True], None)
    summary = {"partial_backup_writer_calls": partial.writers,
               "changed_backup_writer_calls": changed.writers,
               "expired_backup_writer_calls": expired.writers,
               "tampered_preflight_writer_calls": tampered_preflight.writers,
               "tampered_safety_writer_calls": tampered_safety.writers,
               "postwrite_mismatch_writer_calls": postwrite.writers,
               "postwrite_mismatch_boundary_accepted": False,
               "successful_full_backup_passes": success.backups,
               "guest_screen_hashes": {name: digest(path.read_bytes())
                                       for name, path in screens.items()},
               "no_usb_or_emulator_process": True, "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
