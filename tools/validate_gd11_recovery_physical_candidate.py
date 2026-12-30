"""Fake-only controls for the disabled GD11 physical recovery candidate."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import tempfile
import time
import subprocess
from unittest.mock import patch

from audit_launcher_registry import ROOT
import run_gd11_recovery_physical_candidate as candidate
import run_gd11_recovery_candidate as offline


STATUS75 = Path(json.loads(offline.PINNED["GDNEXT75"][0].read_text())["screenshot"])
BLOCK42 = Path(json.loads(offline.PINNED["GD11ST42"][0].read_text())["screenshot"])
WRITER42 = ROOT / ".build/usb-control/v7-hardware-probe-2026-12-29-a/v7-GD10-one-writer-e8e79f4fc7c24fc7ad2a8fb0db1a1669-result.png"
STATUS76 = ROOT / ".build/v7-GD11-recovery-status-iwyo3r0s/complete/gd11-recovery-complete-46b2f7c749a84507b77c1d4e14a03597-result.png"


class Fake:
    def __init__(self, folder: Path, *, safety: int = 42,
                 fail_writer: bool = False, stale_backup: bool = False,
                 stale_probe: bool = False, bad_screen: bool = False,
                 missing_before_run: bool = False):
        self.folder = folder
        self.safety = safety
        self.fail_writer = fail_writer
        self.stale_backup = stale_backup
        self.stale_probe = stale_probe
        self.bad_screen = bad_screen
        self.missing_before_run = missing_before_run
        self.ram: list[str] = []
        self.writes = 0
        self.backups = 0
        self.status_calls = 0

    def identity_sha256(self) -> str:
        return offline.IDENTITY

    def backup_count(self) -> int:
        self.backups += 1
        return 12 if self.stale_backup and self.backups == 2 else 13

    def ram_python_names(self) -> list[str]:
        return self.ram[:]

    def _observation(self, name: str, value: int, source: Path,
                     program: str) -> candidate.Observation:
        path = self.folder / f"{name}-{self.status_calls}.png"
        shutil.copyfile(source, path)
        self.ram = [name]
        return candidate.Observation(name, value, program, str(path),
                                     ("0" * 64 if self.bad_screen else
                                      candidate.digest(path.read_bytes())),
                                     time.time() - (400 if self.stale_probe else 0),
                                     not self.missing_before_run, True)

    def observe(self, name: str) -> candidate.Observation:
        self.status_calls += 1
        if name == "GDBK11":
            return self._observation(name, self.safety, BLOCK42,
                                     candidate.PROBE_HASHES[name])
        return self._observation(name, 75 if self.status_calls == 1 else 76,
                                 STATUS75 if self.status_calls == 1 else STATUS76,
                                 candidate.PROBE_HASHES[name])

    def cleanup(self, name: str) -> None:
        if self.ram != [name]:
            raise RuntimeError("fake cleanup crossed RAM boundary")
        self.ram = []

    def writer(self, program: Path) -> candidate.Observation:
        self.writes += 1
        if self.fail_writer:
            raise TimeoutError("ambiguous fake recovery writer")
        return self._observation("GDR11", 42, WRITER42,
                                 offline.PINNED["GDR11v2"][1])


def main() -> None:
    if candidate.PHYSICAL_WRITER_ENABLED:
        raise RuntimeError("physical recovery writer unexpectedly enabled")
    offline.verify_static()
    with tempfile.TemporaryDirectory(prefix="gd11-physical-candidate-",
                                     dir=ROOT / ".build") as temporary:
        base = Path(temporary)
        adapter = candidate.PhysicalBackend("FAKE-NO-PORT", base)
        calls = []
        def screenshot_stub(*args, **kwargs):
            calls.append(kwargs["timeout"])
            return subprocess.CompletedProcess(args, 0, "mock screenshot", "")
        with patch.object(candidate, "serial_python", return_value="python"), \
             patch.object(candidate, "ensure_client", return_value=base / "client.py"), \
             patch.object(candidate.subprocess, "run", side_effect=screenshot_stub):
            if adapter.call("--screenshot", str(base / "screen.png")) != "mock screenshot":
                raise RuntimeError("90-second screenshot adapter returned wrong result")
        if calls != [90]:
            raise RuntimeError("screenshot adapter did not use only 90-second timeout")
        if adapter.read_only_get_file_timeout_seconds != 90:
            raise RuntimeError("Archive export timeout is not 90 seconds")
        with patch.object(candidate, "serial_python", return_value="python"), \
             patch.object(candidate, "ensure_client", return_value=base / "client.py"), \
             patch.object(candidate.subprocess, "run",
                          side_effect=subprocess.TimeoutExpired("mock", 90)):
            try:
                adapter.call("--screenshot", str(base / "screen.png"))
            except subprocess.TimeoutExpired:
                pass
            else:
                raise RuntimeError("screenshot timeout was swallowed or retried")
        screenshot_path = base / "one-screen.png"
        screenshot_calls = []
        def screenshot_success(*args):
            screenshot_calls.append(args)
            shutil.copyfile(STATUS75, Path(args[1]))
            return ""
        with patch.object(adapter, "call", side_effect=screenshot_success):
            image = adapter.screenshot(screenshot_path)
        if image.size != (320, 240) or len(screenshot_calls) != 1:
            raise RuntimeError("screenshot method made multiple calls or returned wrong image")
        screenshot_path.write_bytes(b"stale image")
        screenshot_calls.clear()
        def screenshot_timeout(*args):
            screenshot_calls.append(args)
            raise subprocess.TimeoutExpired("mock", 90)
        with patch.object(adapter, "call", side_effect=screenshot_timeout):
            try:
                adapter.screenshot(screenshot_path)
            except subprocess.TimeoutExpired:
                pass
            else:
                raise RuntimeError("screenshot method retried a timeout")
        if screenshot_path.exists() or len(screenshot_calls) != 1:
            raise RuntimeError("screenshot timeout reused a stale image or retried")
        try:
            candidate.run_fake_or_reviewed_backend(Fake(base))
        except RuntimeError as exc:
            if "remain disabled" not in str(exc):
                raise
        else:
            raise RuntimeError("disabled physical claim path was accepted")
        def case(label: str, **options):
            folder = base / label
            folder.mkdir()
            evidence = folder / "recovery-evidence"
            evidence.mkdir()
            fake = Fake(evidence, **options)
            claim = folder / "fixed-claim.json"
            cert = folder / "boundary.json"
            return fake, claim, cert, evidence

        fake, claim, cert, evidence = case("success")
        boundary = candidate.run_fake_or_reviewed_backend(fake, claim=claim,
                                                            certificate=cert,
                                                            evidence_dir=evidence)
        marker = evidence / candidate.EVIDENCE_MARKER_NAME
        if (fake.writes != 1 or boundary["GDNEXT"] != 76 or not claim.is_file() or
                not marker.is_file() or
                not cert.is_file() or boundary["recovery_claim_sha256"] !=
                candidate.digest(claim.read_bytes())):
            raise RuntimeError("fake recovery boundary differed")
        # Deleting the global claim and result still leaves the independent
        # evidence-directory marker as a second one-use barrier.
        cert.unlink()
        claim.unlink()
        try:
            candidate.run_fake_or_reviewed_backend(fake, claim=claim,
                                                    certificate=cert,
                                                    evidence_dir=evidence)
        except RuntimeError as exc:
            if "do not replay" not in str(exc) or fake.writes != 1:
                raise
        else:
            raise RuntimeError("fixed evidence marker allowed replay")
        for label, options, expected_writes in (("occupied", {"safety": 43}, 0),
                                                 ("backup", {"stale_backup": True}, 0),
                                                 ("stale", {"stale_probe": True}, 0),
                                                 ("screen", {"bad_screen": True}, 0),
                                                 ("before_run", {"missing_before_run": True}, 0),
                                                 ("ambiguous", {"fail_writer": True}, 1)):
            fake, claim, cert, evidence = case(label, **options)
            try:
                candidate.run_fake_or_reviewed_backend(fake, claim=claim,
                                                        certificate=cert,
                                                        evidence_dir=evidence)
            except (RuntimeError, TimeoutError):
                if fake.writes != expected_writes:
                    raise RuntimeError(f"{label} writer count differs")
                if label == "ambiguous" and not claim.is_file():
                    raise RuntimeError("ambiguous writer lost fixed claim")
                if label == "ambiguous" and not (evidence / candidate.EVIDENCE_MARKER_NAME).is_file():
                    raise RuntimeError("ambiguous writer lost independent marker")
            else:
                raise RuntimeError(f"{label} was accepted")
        result = {"fake_success": True, "physical_claim_disabled": True,
                  "deleted_claim_replay_refused_by_independent_marker": True,
                  "occupied_backup_stale_screen_and_missing_run_refused": True,
                  "ambiguous_writer_kept_claim": True,
                  "boundary_is_distinct_from_original_GD11_journal": True,
                  "recovery_screens_in_separate_directory": True,
                  "ninety_second_export_and_single_screenshot_timeout": True,
                  "physical_usb_used": False, "physical_writer_enabled": False}
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
