"""Fake and disposable-guest checks for the disabled GD07 physical candidate."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from audit_launcher_registry import ROOT
from validate_resident_v7_controller import INFO, IDENTITY
from validate_resident_v7_desktop_guest import GuestDesktop, PERSISTENT, SIGNED
import run_resident_v7_gd07_usb as gd07
import run_resident_v7_next_guest as continuation
import run_resident_v7_usb as v7


SOURCE = ROOT / ".build/v7-GD06-desktop-guest-mewldl4f/working.flash"
SOURCE_SHA256 = "6ddc0793bd3deee5ac47edb2e3c957e7b12e4dcc2d3d426e0573e5a9d30605f5"
GUEST_PARENT = ROOT / ".build/v7-GD06-desktop-guest-mewldl4f/GD06.jsonl"
GUEST_PARENT_HASH = "b111bcb70d404f25298f35fe4071e56ee0974e72c3142d9022dbb3b0c06e3a1e"


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


class GD07Guest(gd07.GD07Desktop, GuestDesktop):
    """Use GD07 method bodies with disposable guest USB/key transport."""


class Fake:
    def __init__(self, output: Path, preflight: Path, safety: Path):
        self.output, self.preflight, self.safety = output, preflight, safety
        self.ram_name = None
        self.writes = 0

    def info(self) -> str:
        return INFO

    def verify_visible_backup(self, extra, manifest) -> bool:
        return extra == ()

    def ram_python_names(self) -> list[str]:
        return [self.ram_name] if self.ram_name else []

    def status_no_cleanup(self, index: int, phase: str):
        if index != 7 or phase != "preflight":
            raise RuntimeError("fake received wrong stage or phase")
        self.ram_name = "GDNEXT"
        path = self.output / "preflight.png"
        shutil.copyfile(self.preflight, path)
        return 71, path

    def block_no_cleanup(self, index: int, program: Path):
        if index != 7 or digest(program.read_bytes()) != gd07.PROBE_SHA256:
            raise RuntimeError("fake received wrong block probe")
        self.ram_name = "GDBK07"
        path = self.output / "safety.png"
        shutil.copyfile(self.safety, path)
        return 42, path

    def stage_no_cleanup(self, index: int, program: Path):
        self.writes += 1
        raise TimeoutError("ambiguous fake GD07 writer")


def expect_failure(action, fragment: str) -> None:
    try:
        action()
    except RuntimeError as exc:
        if fragment not in str(exc):
            raise AssertionError(f"expected {fragment!r}, got {exc!r}") from exc
    else:
        raise AssertionError(f"expected refusal containing {fragment!r}")


def main() -> None:
    metadata = v7.package()
    if digest(SOURCE.read_bytes()) != SOURCE_SHA256:
        raise RuntimeError("GD06 guest source flash differs")
    parent = gd07.reviewed_parent(gd07.DIRECTORY, metadata)
    if parent.events()[-1]["hash"] != gd07.PARENT_HASH:
        raise RuntimeError("physical GD06 parent hash differs")
    expect_failure(lambda: gd07.reviewed_parent(gd07.DIRECTORY, metadata,
                                                expected_hash="0" * 64),
                   "reviewed physical GD06 journal or intent differs")
    old_screen_hash = gd07.SCREEN_HASHES["block_postflight_observed"]
    gd07.SCREEN_HASHES["block_postflight_observed"] = "0" * 64
    try:
        expect_failure(lambda: gd07.reviewed_parent(gd07.DIRECTORY, metadata),
                       "screen differs")
    finally:
        gd07.SCREEN_HASHES["block_postflight_observed"] = old_screen_hash
    old_intent_hash = gd07.INTENT_SHA256
    gd07.INTENT_SHA256 = "0" * 64
    try:
        expect_failure(lambda: gd07.reviewed_parent(gd07.DIRECTORY, metadata),
                       "journal or intent differs")
    finally:
        gd07.INTENT_SHA256 = old_intent_hash
    probe = gd07.pinned_probe()
    old_probe_hash = gd07.PROBE_MANIFEST_SHA256
    gd07.PROBE_MANIFEST_SHA256 = "0" * 64
    try:
        expect_failure(gd07.pinned_probe, "probe differs")
    finally:
        gd07.PROBE_MANIFEST_SHA256 = old_probe_hash
    disconnected = gd07.GD07Desktop("UNCONNECTED-FAKE", ROOT / ".build")
    disconnected.call = lambda *args: (_ for _ in ()).throw(AssertionError("USB called"))
    expect_failure(lambda: disconnected.stage_no_cleanup(7,
                   v7.PACKAGE / "stage-07-data.py"), "physical GD07 writer remains disabled")
    no_port = subprocess.run(
        [sys.executable, str(ROOT / "tools/run_resident_v7_gd07_usb.py"),
         "--phase", "write", "--port", "COM4", "--journal-dir", str(gd07.DIRECTORY)],
        cwd=ROOT, capture_output=True, text=True)
    if no_port.returncode == 0 or "physical GD07 writer remains disabled" not in no_port.stderr:
        raise RuntimeError("GD07 CLI did not refuse physical writer before opening USB")
    output = Path(tempfile.mkdtemp(prefix="v7-GD07-desktop-guest-", dir=ROOT / ".build"))
    guest = GD07Guest(output, SOURCE)
    before = guest.flash.read_bytes()
    runner = continuation.BlockController(7, guest, v7.Journal(output / "GD07.jsonl"),
        v7.Journal(GUEST_PARENT), GUEST_PARENT_HASH, metadata, probe, identity=IDENTITY)
    if runner.phase("preflight")["next"] != "manual_GDNEXT_cleanup_then_safety":
        raise RuntimeError("GD07 guest preflight did not stop for manual cleanup")
    expect_failure(lambda: runner.phase("safety"), "RAM Python directory is not empty")
    guest.cleanup("GDNEXT")
    if runner.phase("safety")["next"] != "manual_block_probe_cleanup_then_write":
        raise RuntimeError("GD07 guest safety did not stop for manual cleanup")
    expect_failure(lambda: runner.phase("write"), "RAM Python directory is not empty")
    guest.cleanup("GDBK07")
    # The test-only flag change reaches disposable emulator flash, never COM4.
    gd07.PHYSICAL_GD07_WRITER_ENABLED = True
    try:
        written = runner.phase("write")
    finally:
        gd07.PHYSICAL_GD07_WRITER_ENABLED = False
    if written["next"] != "manual_stage_cleanup_then_postflight":
        raise RuntimeError("GD07 guest writer did not stop after one stage")
    expect_failure(lambda: runner.phase("write"), "intent exists")
    guest.cleanup("GD07")
    boundary = runner.phase("postflight")
    if boundary["GDNEXT"] != 72:
        raise RuntimeError("GD07 guest postflight did not reach GDNEXT 72")
    guest.cleanup("GDNEXT")
    image = guest.flash.read_bytes()
    stage = metadata["by_index"][7]
    begin = 16 + int(stage["target_vma"], 16)
    if (digest(image[begin:begin + 256]) != stage["content_sha256"] or
            image[SIGNED] != before[SIGNED] or
            image[PERSISTENT.start:begin] != before[PERSISTENT.start:begin] or
            image[begin + 256:PERSISTENT.stop] !=
                before[begin + 256:PERSISTENT.stop]):
        raise RuntimeError("GD07 guest wrote outside its exact 256-byte block")
    occupied = bytearray(before)
    desired = image[begin:begin + 256]
    occupied_offset = next(i for i, value in enumerate(desired) if value & 1)
    occupied[begin + occupied_offset] = 0  # A desired one-bit cannot be restored.
    occupied_flash = output / "occupied-source.flash"
    occupied_flash.write_bytes(occupied)
    occupied_dir = output / "occupied"
    occupied_dir.mkdir()
    blocked_guest = GD07Guest(occupied_dir, occupied_flash)
    blocked = continuation.BlockController(7, blocked_guest,
        v7.Journal(occupied_dir / "GD07.jsonl"), v7.Journal(GUEST_PARENT),
        GUEST_PARENT_HASH, metadata, probe, identity=IDENTITY)
    blocked.phase("preflight")
    blocked_guest.cleanup("GDNEXT")
    expect_failure(lambda: blocked.phase("safety"), "target is not erased")
    if (blocked_guest.flash.read_bytes()[PERSISTENT] != bytes(occupied)[PERSISTENT] or
            blocked.intent.exists()):
        raise RuntimeError("occupied GD07 target wrote flash or reached writer intent")
    rows = runner.journal.events()
    preflight = Path(next(r for r in rows if r["event"] == "block_preflight_ok")["screenshot"])
    safety = Path(next(r for r in rows if r["event"] == "block_safety_observed")["screenshot"])
    fake_dir = output / "fake"
    fake_dir.mkdir()
    fake = Fake(fake_dir, preflight, safety)
    fake_runner = continuation.BlockController(7, fake,
        v7.Journal(fake_dir / "GD07.jsonl"), v7.Journal(GUEST_PARENT),
        GUEST_PARENT_HASH, metadata, probe, identity=IDENTITY)
    fake_runner.phase("preflight")
    fake.ram_name = None
    fake_runner.phase("safety")
    fake.ram_name = None
    expect_failure(lambda: fake_runner.phase("write"), "ambiguous; do not retry")
    fake_runner.journal.path.unlink()
    replay = continuation.BlockController(7, fake,
        v7.Journal(fake_dir / "GD07.jsonl"), v7.Journal(GUEST_PARENT),
        GUEST_PARENT_HASH, metadata, probe, identity=IDENTITY)
    fake.ram_name = None
    replay.phase("preflight")
    fake.ram_name = None
    replay.phase("safety")
    fake.ram_name = None
    expect_failure(lambda: replay.phase("write"), "intent exists")
    if fake.writes != 1:
        raise RuntimeError("stage journal recreation replayed the GD07 writer")
    result = {"physical_GD06_parent_hash": gd07.PARENT_HASH,
              "physical_GD07_writer_enabled": gd07.PHYSICAL_GD07_WRITER_ENABLED,
              "probe_sha256": gd07.PROBE_SHA256,
              "guest_GDNEXT": [71, 72],
              "guest_target_sha256": stage["content_sha256"],
              "signed_and_other_persistent_bytes_unchanged": True,
              "occupied_target_refused_before_writer": True,
              "ambiguous_writer_replay_blocked_after_journal_recreation": True,
              "physical_usb_used": False, "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
