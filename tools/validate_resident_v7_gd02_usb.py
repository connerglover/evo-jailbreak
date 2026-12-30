"""Offline fake and concrete guest controls for the disabled physical GD02 CLI."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace

from audit_launcher_registry import ROOT
from validate_resident_v7_controller import INFO, IDENTITY
from validate_resident_v7_desktop_guest import GuestDesktop, PERSISTENT, SIGNED
import run_resident_v7_gd02_usb as gd02
import run_resident_v7_next_guest as continuation
import run_resident_v7_usb as v7
import usb_client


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
    captured = []
    original_python = usb_client.serial_python
    original_client = usb_client.ensure_client
    original_run = usb_client.subprocess.run
    def fake_run(command, **kwargs):
        captured.append((list(command), kwargs["timeout"]))
        if "Image7" in command:
            raise subprocess.TimeoutExpired(command, kwargs["timeout"])
        return SimpleNamespace(returncode=0, stdout="", stderr="")
    usb_client.serial_python = lambda: "fake-python"
    usb_client.ensure_client = lambda: Path("fake-evo-client.py")
    usb_client.subprocess.run = fake_run
    try:
        standard = usb_client.UsbTransport("FAKE-NO-PORT", ROOT / ".build")
        reviewed = gd02.GD02Desktop("FAKE-NO-PORT", ROOT / ".build")
        standard.call("--get-file", "Image1", "5", "unused")
        reviewed.call("--get-file", "Image1", "5", "unused")
        reviewed.call("--get-info")
        before_timeout = len(captured)
        try:
            reviewed.call("--get-file", "Image7", "5", "unused")
        except subprocess.TimeoutExpired:
            pass
        else:
            raise RuntimeError("read-only export timeout did not stop")
        if (len(captured) != before_timeout + 1 or
                [timeout for _, timeout in captured] != [30, 90, 30, 90]):
            raise RuntimeError("GD02 export timeout or no-retry behavior differs")
    finally:
        usb_client.serial_python = original_python
        usb_client.ensure_client = original_client
        usb_client.subprocess.run = original_run
    old_manifest_hash = gd02.PROBE_MANIFEST_SHA256
    gd02.PROBE_MANIFEST_SHA256 = "0" * 64
    try:
        expect_failure(gd02.pinned_probe, "probe differs")
    finally:
        gd02.PROBE_MANIFEST_SHA256 = old_manifest_hash
    no_usb = gd02.GD02Desktop("UNCONNECTED-FAKE", ROOT / ".build")
    no_usb.call = lambda *args: (_ for _ in ()).throw(AssertionError("USB called"))
    original_writer_flag = gd02.PHYSICAL_GD02_WRITER_ENABLED
    gd02.PHYSICAL_GD02_WRITER_ENABLED = False
    try:
        expect_failure(lambda: no_usb.stage_no_cleanup(2,
            v7.PACKAGE / "stage-02-data.py"), "physical GD02 writer remains disabled")
    finally:
        gd02.PHYSICAL_GD02_WRITER_ENABLED = original_writer_flag
    expect_failure(lambda: gd02.reviewed_parent(ROOT / ".build", metadata),
                   "reviewed physical journal directory")

    class TimedBackup:
        def info(self):
            return INFO
        def verify_visible_backup(self, extra, manifest):
            raise subprocess.TimeoutExpired(["--get-file", "Image7"], 90)
        def ram_python_names(self):
            return []
    timed_dir = Path(tempfile.mkdtemp(prefix="v7-GD02-timeout-", dir=ROOT / ".build"))
    timed = continuation.BlockController(2, TimedBackup(),
        v7.Journal(timed_dir / "GD02.jsonl"), v7.Journal(GUEST_PARENT),
        GUEST_PARENT_HASH, metadata, probe, identity=IDENTITY)
    try:
        timed.phase("preflight")
    except subprocess.TimeoutExpired:
        pass
    else:
        raise RuntimeError("read-only export timeout did not halt preflight")
    if timed.journal.events() or timed.intent.exists():
        raise RuntimeError("timeout left GD02 journal or writer intent")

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
        gd02.PHYSICAL_GD02_WRITER_ENABLED = original_writer_flag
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
               "physical_GD02_writer_enabled": original_writer_flag,
               "probe_sha256": gd02.PROBE_SHA256,
               "guest_GDNEXT": [66, 67],
               "guest_target_sha256": stage["content_sha256"],
               "signed_and_other_persistent_bytes_unchanged": True,
               "fake_parent_screenshot_probe_and_writer_gate_refusals": True,
               "read_only_export_timeout_seconds": 90,
               "no_automatic_retry_after_timeout": True,
               "timeout_before_probe_left_no_stage_or_writer_journal": True,
               "physical_usb_used": False, "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
