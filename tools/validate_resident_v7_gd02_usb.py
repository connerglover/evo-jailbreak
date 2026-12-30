"""Offline fake and concrete guest controls for the disabled physical GD02 CLI."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from audit_launcher_registry import ROOT
from validate_resident_v7_controller import IDENTITY
from validate_resident_v7_desktop_guest import GuestDesktop, PERSISTENT, SIGNED
import run_resident_v7_gd02_usb as gd02
import run_resident_v7_next_guest as continuation
import run_resident_v7_usb as v7


SOURCE = ROOT / ".build/v7-stage1-guest-vk7lkftm/guest/working.flash"
SOURCE_SHA256 = "b98d2028d32bdb5c8c18219b2a9db50d7436fe9de687951e5d9c248a6246d223"
GUEST_PARENT = ROOT / ".build/v7-stage1-guest-vk7lkftm/guest/v7-stage1.jsonl"
GUEST_PARENT_HASH = "dc28eefde8a1616f35f15711721073c1fee3d9302e2b16e9b48697d1a0568cbd"


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


class GD02Guest(gd02.GD02Desktop, GuestDesktop):
    """Physical GD02 method bodies, disposable guest USB/key transport."""


def expect_failure(fn, fragment: str) -> None:
    try:
        fn()
    except RuntimeError as exc:
        if fragment not in str(exc):
            raise AssertionError(f"expected {fragment!r}, got {exc!r}") from exc
    else:
        raise AssertionError(f"expected refusal containing {fragment!r}")


def main() -> None:
    metadata = v7.package()
    if digest(SOURCE.read_bytes()) != SOURCE_SHA256:
        raise RuntimeError("pinned GD01 guest flash differs")
    parent = gd02.reviewed_parent(gd02.DIRECTORY, metadata)
    if parent.events()[-1]["hash"] != gd02.PARENT_HASH:
        raise RuntimeError("physical parent hash differs")
    expect_failure(lambda: gd02.reviewed_parent(gd02.DIRECTORY, metadata,
                                                expected_hash="0" * 64),
                   "reviewed physical GD01 journal or intent differs")
    old_hash = gd02.SCREEN_HASHES["stage_one_postflight_observed"]
    gd02.SCREEN_HASHES["stage_one_postflight_observed"] = "0" * 64
    try:
        expect_failure(lambda: gd02.reviewed_parent(gd02.DIRECTORY, metadata),
                       "screen differs")
    finally:
        gd02.SCREEN_HASHES["stage_one_postflight_observed"] = old_hash
    probe = gd02.pinned_probe()
    if probe["program_sha256"] != gd02.PROBE_SHA256:
        raise RuntimeError("GD02 source-generated probe differs")
    old_manifest_hash = gd02.PROBE_MANIFEST_SHA256
    gd02.PROBE_MANIFEST_SHA256 = "0" * 64
    try:
        expect_failure(gd02.pinned_probe, "probe differs")
    finally:
        gd02.PROBE_MANIFEST_SHA256 = old_manifest_hash
    no_usb = gd02.GD02Desktop("UNCONNECTED-FAKE", ROOT / ".build")
    no_usb.call = lambda *args: (_ for _ in ()).throw(AssertionError("USB called"))
    expect_failure(lambda: no_usb.stage_no_cleanup(2,
        v7.PACKAGE / "stage-02-data.py"), "physical GD02 writer remains disabled")
    request = subprocess.run([sys.executable,
                              str(ROOT / "tools/run_resident_v7_gd02_usb.py"),
                              "--phase", "write", "--port", "COM4", "--journal-dir",
                              str(gd02.DIRECTORY)], capture_output=True, text=True)
    if request.returncode == 0 or "writer remains disabled" not in request.stderr:
        raise RuntimeError("physical GD02 CLI did not refuse before USB creation")

    output = Path(tempfile.mkdtemp(prefix="v7-GD02-desktop-guest-", dir=ROOT / ".build"))
    guest = GD02Guest(output, SOURCE)
    before = guest.flash.read_bytes()
    runner = continuation.BlockController(2, guest,
        v7.Journal(output / "GD02.jsonl"), v7.Journal(GUEST_PARENT),
        GUEST_PARENT_HASH, metadata, probe, identity=IDENTITY)
    if runner.phase("preflight")["next"] != "manual_GDNEXT_cleanup_then_safety":
        raise RuntimeError("GD02 preflight did not stop for manual cleanup")
    expect_failure(lambda: runner.phase("safety"), "RAM Python directory is not empty")
    guest.cleanup("GDNEXT")
    if runner.phase("safety")["next"] != "manual_block_probe_cleanup_then_write":
        raise RuntimeError("GD02 safety did not stop for manual cleanup")
    expect_failure(lambda: runner.phase("write"), "RAM Python directory is not empty")
    guest.cleanup("GDBK02")
    # The physical flag is changed only in this disposable guest process.
    gd02.PHYSICAL_GD02_WRITER_ENABLED = True
    try:
        written = runner.phase("write")
    finally:
        gd02.PHYSICAL_GD02_WRITER_ENABLED = False
    if written["next"] != "manual_stage_cleanup_then_postflight":
        raise RuntimeError("GD02 guest writer did not stop after one stage")
    expect_failure(lambda: runner.phase("write"), "intent exists")
    guest.cleanup("GD02")
    boundary = runner.phase("postflight")
    if boundary["GDNEXT"] != 67:
        raise RuntimeError("GD02 guest postflight did not reach GDNEXT 67")
    guest.cleanup("GDNEXT")
    image = guest.flash.read_bytes()
    stage = metadata["by_index"][2]
    begin = 16 + int(stage["target_vma"], 16)
    if (digest(image[begin:begin + 256]) != stage["content_sha256"] or
            image[SIGNED] != before[SIGNED] or
            image[PERSISTENT.start:begin] != before[PERSISTENT.start:begin] or
            image[begin + 256:PERSISTENT.stop] !=
            before[begin + 256:PERSISTENT.stop]):
        raise RuntimeError("GD02 guest write changed bytes outside intended block")
    summary = {"physical_GD01_parent_hash": gd02.PARENT_HASH,
               "physical_GD02_writer_enabled": gd02.PHYSICAL_GD02_WRITER_ENABLED,
               "probe_sha256": gd02.PROBE_SHA256,
               "guest_GDNEXT": [66, 67],
               "guest_target_sha256": stage["content_sha256"],
               "signed_and_other_persistent_bytes_unchanged": True,
               "fake_parent_screenshot_probe_and_writer_gate_refusals": True,
               "physical_usb_used": False, "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
