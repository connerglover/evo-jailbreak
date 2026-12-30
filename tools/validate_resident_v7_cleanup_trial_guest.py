"""One disposable guest USB trial and focused refusal controls; no COM4."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from audit_launcher_registry import ROOT
from validate_resident_v7_controller import IDENTITY
from validate_resident_v7_desktop_guest import GuestDesktop, INFO, PERSISTENT, SIGNED
import run_resident_v7_cleanup_trial_usb as cleanup
import run_resident_v7_multiblock_usb as multi
import run_resident_v7_usb as v7


SOURCE = ROOT / ".build/v7-multiblock-guest-gd07-gd08/GD07/working.flash"
SCREEN72 = (v7.PHYSICAL_PROBE_DIR /
            "v7-GD07-postflight-status-4f79c213051d4e4b9522a1cbe92a67f4-result.png")


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def expect_failure(action, fragment: str) -> None:
    try:
        action()
    except RuntimeError as exc:
        if fragment not in str(exc):
            raise AssertionError(f"expected {fragment!r}, got {exc!r}") from exc
    else:
        raise AssertionError(f"expected refusal: {fragment}")


class Fake:
    def __init__(self, folder: Path, *, extra: bool = False, wrong: bool = False):
        self.folder, self.extra, self.wrong = folder, extra, wrong
        self.name = None
        self.deletions = 0

    def info(self) -> str:
        return INFO

    def call(self, *args):
        if args != ("--list-files",):
            raise RuntimeError("fake accepted an unexpected operation")
        rows = ["  Image1 type=5 size=100 ARC"]
        if self.name:
            rows.append(f"  {self.name} type=15 size=100 RAM")
            if self.extra:
                rows.append("  UNWANTED type=15 size=100 RAM")
        return "\n".join(rows) + "\n"

    def ram_python_names(self):
        return [] if self.name is None else [self.name]

    def run_program(self, program: Path, name: str, label: str):
        if name != "GDNEXT" or digest(program.read_bytes()) != v7.GDNEXT_SHA256:
            raise RuntimeError("fake received a different read-only program")
        self.name = "OTHER" if self.wrong else name
        screen = self.folder / "result.png"
        shutil.copyfile(SCREEN72, screen)
        return screen

    def cleanup(self, name: str):
        self.deletions += 1
        if self.name != name:
            raise RuntimeError("wrong cleanup target")
        self.name = None


def main() -> dict:
    multi.reviewed_physical_gd07_parent(v7.package())
    refused = subprocess.run([sys.executable,
        str(ROOT / "tools/run_resident_v7_cleanup_trial_usb.py"),
        "--trial-cleanup", "--port", "UNCONNECTED", "--journal-dir",
        str(ROOT / ".build/usb-control/v7-cleanup-trial-refusal")],
        cwd=ROOT, capture_output=True, text=True)
    if (refused.returncode == 0 or
            "requires --trial-cleanup --port COM4" not in refused.stderr):
        raise RuntimeError("read-only trial accepted an unreviewed physical port")
    if not SOURCE.is_file() or not SCREEN72.is_file():
        raise RuntimeError("reviewed guest source or pinned GDNEXT72 screen missing")
    source = SOURCE.read_bytes()
    folder = Path(tempfile.mkdtemp(prefix="v7-cleanup-trial-", dir=ROOT / ".build"))
    positive = folder / "guest"
    result = cleanup.trial(lambda where: GuestDesktop(where, SOURCE), positive,
                           expected_identity=IDENTITY)
    guest_flash = (positive / "working.flash").read_bytes()
    if (result["GDNEXT"] != 72 or result["flash_writer_used"] or
            guest_flash[PERSISTENT] != source[PERSISTENT] or
            guest_flash[SIGNED] != source[SIGNED] or
            not (positive / "cleanup-trial.jsonl").is_file()):
        raise RuntimeError("guest RAM cleanup changed flash or missed its boundary")
    rows = v7.Journal(positive / "cleanup-trial.jsonl").events()
    if ([row["event"] for row in rows] !=
            ["session_bound", "audited_parent_bound", "directory_before",
             "probe_result", "exact_name_cleanup_started", "cleanup_boundary_ok"]):
        raise RuntimeError("read-only cleanup journal differs")
    expect_failure(lambda: cleanup.trial(lambda where: GuestDesktop(where, SOURCE),
                                         positive, expected_identity=IDENTITY), "already exists")
    wrong = Fake(folder, wrong=True)
    expect_failure(lambda: cleanup.trial(lambda where: wrong, folder / "wrong",
                                        expected_identity=IDENTITY),
                   "changed more than")
    if wrong.deletions:
        raise RuntimeError("wrong-name cleanup unexpectedly deleted RAM")
    extra = Fake(folder, extra=True)
    expect_failure(lambda: cleanup.trial(lambda where: extra, folder / "extra",
                                        expected_identity=IDENTITY),
                   "changed more than")
    if extra.deletions:
        raise RuntimeError("extra RAM entry cleanup unexpectedly deleted RAM")
    clean = Fake(folder)
    simulated = cleanup.trial(lambda where: clean, folder / "fake-clean",
                              expected_identity=IDENTITY)
    if clean.deletions != 1 or simulated["flash_writer_used"]:
        raise RuntimeError("fake exact-name cleanup did not complete")
    summary = {"guest_GDNEXT": 72, "guest_flash_sha256": digest(guest_flash),
               "guest_persistent_flash_unchanged": True,
               "guest_signed_image_unchanged": True,
               "wrong_name_refused_before_delete": True,
               "extra_ram_entry_refused_before_delete": True,
               "repeated_trial_refused": True, "physical_usb_used": False,
               "unreviewed_port_refused_before_usb": True,
               "evidence_dir": str(folder)}
    (folder / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
