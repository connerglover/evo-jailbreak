"""Offline fake and concrete guest checks for the review-gated GD01 CLI."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from audit_launcher_registry import ROOT
from resident_gd01_safety_ocr import decode_safety
from validate_resident_v7_controller import INFO, IDENTITY
from validate_resident_v7_desktop_guest import GuestDesktop, SIGNED, PERSISTENT
import run_resident_v7_stage1_usb as s1
import run_resident_v7_usb as v7


SOURCE = ROOT / ".build/v7-desktop-guest-x84u3gng/fresh/working.flash"
SOURCE_SHA256 = "2361209e893b7032c7c03a593f64a06a40cb8b525b73f0458b82abe85a6cf9df"


class StageOneGuest(s1.StageOneDesktop, GuestDesktop):
    """Use the real stage-one adapter with the disposable guest USB bridge."""


class Fake:
    def __init__(self, directory: Path, initial: Path, following: Path,
                 safety: Path):
        self.directory = directory
        self.initial = initial
        self.following = following
        self.safety = safety
        self.status = 65
        self.safety_status = 42
        self.ram_name = None
        self.backup_ok = True
        self.info_text = INFO
        self.fail_write = False
        self.writes = 0
        self.backup_checks = 0

    def info(self) -> str:
        return self.info_text

    def verify_visible_backup(self, extra, manifest) -> bool:
        self.backup_checks += 1
        return self.backup_ok and extra == ()

    def ram_python_names(self) -> list[str]:
        return [self.ram_name] if self.ram_name else []

    def status_no_cleanup(self, phase: str) -> tuple[int, Path]:
        self.ram_name = "GDNEXT"
        source = self.initial if self.status == 65 else self.following
        result = self.directory / f"{phase}-{self.backup_checks}.png"
        shutil.copyfile(source, result)
        return self.status, result

    def safety_no_cleanup(self) -> tuple[int, Path]:
        self.ram_name = "GD1SAFE"
        result = self.directory / f"safety-{self.backup_checks}.png"
        shutil.copyfile(self.safety, result)
        return self.safety_status, result

    def stage_one_no_cleanup(self, path: Path) -> tuple[str, Path]:
        self.writes += 1
        if self.fail_write:
            raise TimeoutError("ambiguous fake transfer")
        result = self.directory / "gd01-result.png"
        shutil.copyfile(v7.NATIVE42_REFERENCE, result)
        self.ram_name = "GD01"
        self.status = 66
        return "NATIVE 42", result


def expect_failure(fn, fragment: str) -> None:
    try:
        fn()
    except RuntimeError as exc:
        if fragment not in str(exc):
            raise AssertionError(f"expected {fragment!r}, got {exc!r}") from exc
    else:
        raise AssertionError(f"expected refusal containing {fragment!r}")


def make_runner(directory: Path, fake, metadata: dict) -> s1.StageOne:
    return s1.StageOne(fake, v7.Journal(directory / "v7-stage1.jsonl"),
                       v7.Journal(v7.PHYSICAL_PROBE_DIR / "v7-probe.jsonl"),
                       metadata, identity=IDENTITY,
                       intent_path=directory / "parent-GD01-writer-intent.json")


def main() -> None:
    metadata = v7.package()
    if hashlib.sha256(SOURCE.read_bytes()).hexdigest() != SOURCE_SHA256:
        raise RuntimeError("disposable GD00 guest source differs")
    output = Path(tempfile.mkdtemp(prefix="v7-stage1-guest-", dir=ROOT / ".build"))
    guest_dir = output / "guest"
    guest_dir.mkdir()
    guest = StageOneGuest(guest_dir, SOURCE)
    runner = make_runner(guest_dir, guest, metadata)
    runner.require_stage_zero()  # Actual, read-only physical GD00 journal and screenshots.
    source = guest.flash.read_bytes()
    stage = metadata["by_index"][1]
    begin = 16 + int(stage["target_vma"], 16)
    if source[begin:begin + 256] != b"\xff" * 256:
        raise RuntimeError("stage-one guest target is not erased")
    expect_failure(lambda: runner.phase("write"), "preflight")
    preflight = runner.phase("preflight")
    if preflight["stage"] != 1 or guest.ram_name != "GDNEXT":
        raise RuntimeError("guest preflight did not leave GDNEXT for manual cleanup")
    expect_failure(lambda: runner.phase("write"), "RAM Python directory is not empty")
    guest.cleanup("GDNEXT")  # Guest bridge models the operator's manual deletion.
    expect_failure(lambda: runner.phase("write"), "independent GD01 safety screen")
    safety = runner.phase("safety")
    if safety["stage"] != 1 or guest.ram_name != "GD1SAFE":
        raise RuntimeError("independent guest safety probe did not leave its RAM script")
    expect_failure(lambda: runner.phase("write"), "RAM Python directory is not empty")
    guest.cleanup("GD1SAFE")
    writer = runner.phase("write")
    if writer["stage"] != 1 or guest.ram_name != "GD01":
        raise RuntimeError("GD01 did not stop after exactly one guest writer")
    expect_failure(lambda: runner.phase("write"), "cannot be retried")
    expect_failure(lambda: runner.phase("postflight"), "RAM Python directory is not empty")
    guest.cleanup("GD01")
    result = runner.phase("postflight")
    if result["GDNEXT"] != 66 or guest.ram_name != "GDNEXT":
        raise RuntimeError("guest GD01 postflight did not report GDNEXT 66")
    expect_failure(lambda: runner.phase("postflight"), "already completed")
    guest.cleanup("GDNEXT")
    image = guest.flash.read_bytes()
    if (hashlib.sha256(image[begin:begin + 256]).hexdigest() != stage["content_sha256"] or
            image[SIGNED] != source[SIGNED] or
            image[PERSISTENT.start:begin] != source[PERSISTENT.start:begin] or
            image[begin + 256:PERSISTENT.stop] !=
            source[begin + 256:PERSISTENT.stop]):
        raise RuntimeError("guest GD01 escaped its exact 256-byte Archive target")
    rows = runner.journal.events()
    screenshots = [row for row in rows if "screenshot" in row]
    if (len(screenshots) != 4 or len({r["screenshot"] for r in screenshots}) != 4 or
            any(hashlib.sha256(Path(r["screenshot"]).read_bytes()).hexdigest() !=
                r["sha256"] for r in screenshots)):
        raise RuntimeError("GD01 audit screenshots are not distinct and intact")
    if decode_safety(Path(screenshots[1]["screenshot"])) != 42:
        raise RuntimeError("independent GD01 safety screenshot differs")

    occupied_source = bytearray(source)
    occupied_source[begin] = 0  # Desired first byte is 0x75, so this cannot be repaired.
    occupied_file = output / "occupied-stage1.flash"
    occupied_file.write_bytes(occupied_source)
    occupied_dir = output / "occupied"
    occupied_dir.mkdir()
    occupied = StageOneGuest(occupied_dir, occupied_file)
    blocked = make_runner(occupied_dir, occupied, metadata)
    if blocked.phase("preflight")["stage"] != 1:
        raise RuntimeError("occupied target did not reach the GD01 preflight")
    occupied.cleanup("GDNEXT")
    expect_failure(lambda: blocked.phase("safety"), "independent GD01 safety needs")
    if (occupied.flash.read_bytes()[PERSISTENT] !=
            bytes(occupied_source)[PERSISTENT] or
            blocked.journal.has("stage_one_writer_started") or
            blocked.intent_path.exists()):
        raise RuntimeError("occupied GD01 target reached writer or changed flash")

    initial = Path(screenshots[0]["screenshot"])
    safety_screen = Path(screenshots[1]["screenshot"])
    following = Path(screenshots[3]["screenshot"])
    bad_dir = output / "fake"
    bad_dir.mkdir()
    fake = Fake(bad_dir, initial, following, safety_screen)
    bad = make_runner(bad_dir, fake, metadata)
    expect_failure(lambda: s1.StageOne(fake, bad.journal, bad.parent, metadata,
                                       parent_hash="0" * 64, identity=IDENTITY).phase("preflight"),
                   "reviewed physical GD00 journal boundary differs")
    fake.ram_name = "LEFTOVER"
    expect_failure(lambda: bad.phase("preflight"), "RAM Python directory is not empty")
    fake.ram_name = None
    fake.backup_ok = False
    expect_failure(lambda: bad.phase("preflight"), "13 visible Archive exports differ")
    fake.backup_ok = True
    fake.info_text = INFO.replace("id: 123456789", "id: 123456788")
    expect_failure(lambda: bad.phase("preflight"), "device identity differs")
    fake.info_text = INFO
    fake.status = 66
    expect_failure(lambda: bad.phase("preflight"), "needs GDNEXT 65")
    fake.ram_name = None
    fake.status = 65
    bad.phase("preflight")
    fake.ram_name = None
    bad.phase("safety")
    fake.ram_name = None
    fake.fail_write = True
    expect_failure(lambda: bad.phase("write"), "ambiguous; do not retry")
    expect_failure(lambda: bad.phase("write"), "cannot be retried")
    if fake.writes != 1 or not bad.intent_path.is_file():
        raise RuntimeError("ambiguous fake GD01 writer was replayed")
    bad.journal.path.unlink()
    replay = make_runner(bad_dir, fake, metadata)
    fake.ram_name = None
    replay.phase("preflight")
    fake.ram_name = None
    replay.phase("safety")
    fake.ram_name = None
    expect_failure(lambda: replay.phase("write"), "durable GD01 writer intent")
    if fake.writes != 1:
        raise RuntimeError("stage-one journal recreation replayed ambiguous writer")

    tamper_dir = output / "tampered"
    tamper_dir.mkdir()
    tamper = Fake(tamper_dir, initial, following, safety_screen)
    tampered = make_runner(tamper_dir, tamper, metadata)
    tampered.phase("preflight")
    tamper.ram_name = None
    tampered.phase("safety")
    tamper.ram_name = None
    screenshot = next(r for r in tampered.journal.events()
                      if r["event"] == "stage_one_preflight_ok")["screenshot"]
    with Path(screenshot).open("ab") as stream:
        stream.write(b"altered")
    expect_failure(lambda: tampered.phase("write"), "screenshot or status differs")
    if tamper.writes:
        raise RuntimeError("tampered preflight reached GD01 writer")
    no_port = subprocess.run([sys.executable, str(ROOT / "tools/run_resident_v7_stage1_usb.py"),
                              "--phase", "write", "--port", "COM4", "--journal-dir",
                              str(v7.PHYSICAL_PROBE_DIR)], capture_output=True, text=True)
    if no_port.returncode == 0 or "physical GD01 remains disabled" not in no_port.stderr:
        raise RuntimeError("review-gated CLI did not refuse COM4 before adapter creation")
    summary = {"source_flash_sha256": SOURCE_SHA256,
               "GD01_program_sha256": stage["program_sha256"],
               "guest_GDNEXT": [65, 66], "guest_target_sha256": stage["content_sha256"],
               "guest_signed_and_other_flash_unchanged": True,
               "occupied_stage_one_refused_without_flash_change": True,
               "independent_GD00_GD01_safety_screen": True,
               "durable_parent_intent_blocks_journal_recreation": True,
               "fake_identity_backup_busy_status_and_ambiguous_refusals": True,
               "tampered_preflight_refused": True,
               "physical_cli_disabled": True, "screenshots": screenshots,
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
