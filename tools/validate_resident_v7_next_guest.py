"""Exercise source-generated GD02/GD03 probes and one-stage guest controller."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT
from build_resident_v7_block_probe import build
from resident_block_ocr import decode_block
from resident_status_ocr import decode as decode_status
from validate_resident_v7_controller import INFO, IDENTITY
from validate_resident_v7_desktop_guest import GuestDesktop, PERSISTENT, SIGNED
import run_resident_v7_next_guest as next_guest
import run_resident_v7_usb as v7


SOURCE = ROOT / ".build/v7-stage1-guest-vk7lkftm/guest/working.flash"
SOURCE_SHA256 = "b98d2028d32bdb5c8c18219b2a9db50d7436fe9de687951e5d9c248a6246d223"
PARENT = ROOT / ".build/v7-stage1-guest-vk7lkftm/guest/v7-stage1.jsonl"
PARENT_HASH = "dc28eefde8a1616f35f15711721073c1fee3d9302e2b16e9b48697d1a0568cbd"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class BlockGuest(GuestDesktop):
    def status_no_cleanup(self, index: int, phase: str) -> tuple[int, Path]:
        path = self.run_program(v7.PACKAGE / "GDNEXT.py", "GDNEXT",
                                f"guest-GD{index:02d}-{phase}-status")
        return decode_status(path), path

    def block_no_cleanup(self, index: int, path: Path) -> tuple[int, Path]:
        result = self.run_program(path, f"GDBK{index:02d}",
                                  f"guest-GD{index:02d}-safety")
        return decode_block(result), result

    def stage_no_cleanup(self, index: int, path: Path) -> tuple[str, Path]:
        result = self.run_program(path, f"GD{index:02d}",
                                  f"guest-GD{index:02d}-writer")
        self.native42(result)
        return "NATIVE 42", result


class FakeAmbiguous:
    def __init__(self, directory: Path, status_screen: Path, safety_screen: Path):
        self.directory = directory
        self.status_screen = status_screen
        self.safety_screen = safety_screen
        self.ram_name = None
        self.writes = 0

    def info(self) -> str:
        return INFO

    def verify_visible_backup(self, extra, manifest) -> bool:
        return extra == ()

    def ram_python_names(self) -> list[str]:
        return [self.ram_name] if self.ram_name else []

    def status_no_cleanup(self, index, phase):
        self.ram_name = "GDNEXT"
        path = self.directory / f"{phase}.png"
        shutil.copyfile(self.status_screen, path)
        return 66, path

    def block_no_cleanup(self, index, program):
        self.ram_name = "GDBK02"
        path = self.directory / "safety.png"
        shutil.copyfile(self.safety_screen, path)
        return 42, path

    def stage_no_cleanup(self, index, program):
        self.writes += 1
        raise TimeoutError("simulated uncertain guest transfer")


def expect_failure(fn, fragment: str) -> None:
    try:
        fn()
    except RuntimeError as exc:
        if fragment not in str(exc):
            raise AssertionError(f"expected {fragment!r}, got {exc!r}") from exc
    else:
        raise AssertionError(f"expected refusal containing {fragment!r}")


def controller(index: int, backend, directory: Path, parent: Path,
               parent_hash: str, metadata: dict, probe: dict) -> next_guest.BlockController:
    return next_guest.BlockController(index, backend,
        v7.Journal(directory / f"GD{index:02d}.jsonl"), v7.Journal(parent),
        parent_hash, metadata, probe, identity=IDENTITY)


def run_stage(index: int, output: Path, source: Path, parent: Path,
              parent_hash: str, metadata: dict, probe: dict) -> tuple[Path, str, dict]:
    output.mkdir()
    guest = BlockGuest(output, source)
    original = guest.flash.read_bytes()
    runner = controller(index, guest, output, parent, parent_hash, metadata, probe)
    expect_failure(lambda: runner.phase("write"), "fresh GDNEXT preflight")
    preflight = runner.phase("preflight")
    if preflight["next"] != "manual_GDNEXT_cleanup_then_safety":
        raise RuntimeError("preflight did not stop at manual cleanup")
    expect_failure(lambda: runner.phase("safety"), "RAM Python directory is not empty")
    guest.cleanup("GDNEXT")
    safety = runner.phase("safety")
    if safety["next"] != "manual_block_probe_cleanup_then_write":
        raise RuntimeError("safety did not stop at manual cleanup")
    expect_failure(lambda: runner.phase("write"), "RAM Python directory is not empty")
    guest.cleanup(f"GDBK{index:02d}")
    written = runner.phase("write")
    if written["next"] != "manual_stage_cleanup_then_postflight":
        raise RuntimeError("writer did not stop after exactly one stage")
    expect_failure(lambda: runner.phase("write"), "intent exists")
    guest.cleanup(f"GD{index:02d}")
    boundary = runner.phase("postflight")
    if boundary["GDNEXT"] != 64 + runner.next:
        raise RuntimeError("guest GDNEXT did not advance to the next manifest stage")
    guest.cleanup("GDNEXT")
    stage = metadata["by_index"][index]
    begin = 16 + int(stage["target_vma"], 16)
    image = guest.flash.read_bytes()
    if (digest(image[begin:begin + 256]) != stage["content_sha256"] or
            image[SIGNED] != original[SIGNED] or
            image[PERSISTENT.start:begin] != original[PERSISTENT.start:begin] or
            image[begin + 256:PERSISTENT.stop] !=
            original[begin + 256:PERSISTENT.stop]):
        raise RuntimeError(f"GD{index:02d} changed other persistent bytes")
    rows = runner.journal.events()
    screens = [row for row in rows if "screenshot" in row]
    if (len(screens) != 4 or len({row["screenshot"] for row in screens}) != 4 or
            any(digest(Path(row["screenshot"]).read_bytes()) != row["sha256"]
                for row in screens)):
        raise RuntimeError("one-stage screenshot audit differs")
    return guest.flash, rows[-1]["hash"], {"stage": index,
        "source_sha256": digest(original), "result_sha256": digest(image),
        "target_sha256": stage["content_sha256"],
        "postflight_GDNEXT": boundary["GDNEXT"], "journal": str(runner.journal.path)}


def main() -> None:
    metadata = v7.package()
    if digest(SOURCE.read_bytes()) != SOURCE_SHA256:
        raise RuntimeError("pinned GD01 guest source differs")
    output = Path(tempfile.mkdtemp(prefix="v7-next-guest-", dir=ROOT / ".build"))
    p2 = build(2, output / "probe2")
    repeat = build(2, output / "probe2-repeat")
    p3 = build(3, output / "probe3")
    if p2["program_sha256"] != repeat["program_sha256"]:
        raise RuntimeError("source-generated GD02 probe is not reproducible")
    stage2, hash2, result2 = run_stage(2, output / "GD02", SOURCE, PARENT,
                                       PARENT_HASH, metadata, p2)
    stage3, hash3, result3 = run_stage(3, output / "GD03", stage2,
                                       Path(result2["journal"]), hash2,
                                       metadata, p3)

    # An incompatible target still gives GDNEXT 66, but the independent probe
    # stops before any guarded writer call.
    occupied_image = bytearray(SOURCE.read_bytes())
    target = 16 + int(metadata["by_index"][2]["target_vma"], 16)
    occupied_image[target] = 0
    occupied_file = output / "occupied-GD02.flash"
    occupied_file.write_bytes(occupied_image)
    occupied_dir = output / "occupied"
    occupied_dir.mkdir()
    occupied = BlockGuest(occupied_dir, occupied_file)
    occupied_runner = controller(2, occupied, occupied_dir, PARENT, PARENT_HASH,
                                 metadata, p2)
    occupied_runner.phase("preflight")
    occupied.cleanup("GDNEXT")
    expect_failure(lambda: occupied_runner.phase("safety"), "target is not erased: 46")
    if (occupied_runner.journal.has("block_writer_started") or
            occupied.flash.read_bytes()[PERSISTENT] !=
            bytes(occupied_image)[PERSISTENT]):
        raise RuntimeError("occupied GD02 target reached a writer or changed flash")

    # A separate intent file continues to stop a writer after a journal loss.
    fake_dir = output / "ambiguous"
    fake_dir.mkdir()
    rows2 = v7.Journal(Path(result2["journal"])).events()
    preflight_screen = Path(next(r for r in rows2 if r["event"] ==
                                 "block_preflight_ok")["screenshot"])
    safety_screen = Path(next(r for r in rows2 if r["event"] ==
                              "block_safety_observed")["screenshot"])
    fake = FakeAmbiguous(fake_dir, preflight_screen, safety_screen)
    ambiguous = controller(2, fake, fake_dir, PARENT, PARENT_HASH, metadata, p2)
    ambiguous.phase("preflight")
    fake.ram_name = None
    ambiguous.phase("safety")
    fake.ram_name = None
    expect_failure(lambda: ambiguous.phase("write"), "ambiguous; do not retry")
    # New journal path simulates deletion/recreation; the durable intent stays.
    recreated = next_guest.BlockController(2, fake,
        v7.Journal(fake_dir / "recreated.jsonl"), v7.Journal(PARENT),
        PARENT_HASH, metadata, p2, identity=IDENTITY)
    expect_failure(lambda: recreated.phase("write"), "intent exists")
    if fake.writes != 1:
        raise RuntimeError("ambiguous writer ran more than once")

    summary = {"probe2_sha256": p2["program_sha256"],
               "probe3_sha256": p3["program_sha256"],
               "reproducible_probe2": True, "stages": [result2, result3],
               "occupied_target_refused_before_writer": True,
               "durable_intent_survived_journal_recreation": True,
               "physical_usb_used": False, "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
