"""Offline-only GD11 recovery controller draft with an injected backend.

There is deliberately no serial-port backend or physical CLI mode. The
original ambiguous GD11 writer journal and intent are read and fingerprinted,
never edited. Only a fresh, separate GDR11 recovery claim may call the
injected writer once. Use --self-test for fake-backend controls.

This is not a physical-ready controller: the injected backend's screenshot
decoding/provenance and RAM cleanup are unimplemented here, output paths are
injectable for fake tests, and parent-directory durability is not guaranteed.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time
from typing import Callable, Protocol

from audit_launcher_registry import ROOT


BASE = ROOT / ".build/usb-control"
ORIGINAL = BASE / "v7-hardware-probe-2026-12-29-a"
GD11ST = BASE / "v7-gd11-target-recovery-2026-12-30-a"
GDNEXT = BASE / "v7-gd11-recovery-gdnext-2026-12-30-a"
BACKUP = BASE / "v7-gd11-recovery-archive-2026-12-30-a"
CANDIDATE = ROOT / ".build/v7-gd11-recovery-candidate-v2"
PINNED = {
    "journal": (ORIGINAL / "v7-GD11.jsonl",
                "0a2ab22b5258930adc6de8fee9ab3df6684fc6a84930fab658b6dc8ecdafd4fd"),
    "old_intent": (ORIGINAL / "GD11-writer-intent.json",
                   "41a8588bb0ba644b670de2d08107ece160864c35f01533ffee8c6144db779efe"),
    "GD11ST42": (GD11ST / "result.json",
                   "fe4ad6595b8815fbab29e4312a4e2456d488876f3a8b5bffe0e8efe3dadd4a43"),
    "GD11ST_intent": (GD11ST / "probe-intent.json",
                       "9814a952dbc6ccd0413334219d53b5f69999dd25218aaf91a57c54a1d426591c"),
    "GD11ST_events": (GD11ST / "events.jsonl",
                       "9bbca6a5fe994c9b9d646b4249e0fec848c7f97fd9bf65f5d1c1fae61cc0ee1f"),
    "GDNEXT75": (GDNEXT / "result.json",
                   "1e99a7ccb7e2b6109377516624f5ffddcf3a379ea27bbdabe02f91599757e961"),
    "GDNEXT75_intent": (GDNEXT / "probe-intent.json",
                         "56cb54525293d96e39b95a34922910200f3dc726fcf92d278e6ee1e4b3788358"),
    "GDNEXT75_events": (GDNEXT / "events.jsonl",
                         "b19563e59bd03e6ea39d8fea2601bccf6ce21fc961bde805794afb36628303e1"),
    "exports13": (BACKUP / "result.json",
                   "a61bade36d4855162d1b6769a67a1af861a7bffab684c4e13ae260e12ebb45a0"),
    "exports13_directory": (BACKUP / "before-directory.txt",
                             "5686156ecbf9177818dcf73e3baf8b3fad13972ba05bb86ad5397bae1683a684"),
    "GDR11v2": (CANDIDATE / "GDR11.py",
                 "21adc391e0275b271200a0c3a12d444c8f2ea04eefd76dce720a9f15a0a59c78"),
    "GDR11v2_source": (CANDIDATE / "GDR11.S",
                        "e7bd4d56864b4d38dcd11fdfb1668141d5658213f384d5e9e3cfc602b075a34c"),
    "GDR11v2_manifest": (CANDIDATE / "manifest.json",
                          "9b180ef4037cd5cfac1b3d8e5d717c72bdd99deee50e2c38df7852f3d263b5ff"),
}
GDNEXT_PROGRAM = "ff9411e85be32e8c2d5734bcaa563d704c6cd9a1f3fad5342569a74be4b20126"
GDBK11_PROGRAM = "c74a963f29af86feb1e091a8c26a85c0013bfcbc298faea1df00539863c2ed71"
IDENTITY = "d36949b2d1cc503bf7a8eaaccd600ae26402c6b793cf28fef50f101e0e5e7d4c"
MAX_AGE_SECONDS = 300


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@dataclass(frozen=True)
class Observation:
    name: str
    status: int
    program_sha256: str
    screenshot_sha256: str
    captured_at: float


class Backend(Protocol):
    """Future adapter must decode/hash screenshots and clean probe RAM safely.

    It must return actual capture times and verify the 13 exports byte for
    byte. This draft does not provide or enable such a physical adapter.
    """

    def identity_sha256(self) -> str: ...
    def verify_visible_backup(self) -> int: ...
    def probe(self, name: str) -> Observation: ...
    def run_writer(self, program: Path) -> str: ...


def verify_static() -> dict:
    for label, (path, expected) in PINNED.items():
        if not path.is_file() or sha(path) != expected:
            raise RuntimeError(f"pinned {label} evidence changed")
    journal = [json.loads(line) for line in PINNED["journal"][0].read_text(
        encoding="utf-8").splitlines()]
    if (not journal or journal[-1].get("event") != "block_writer_ambiguous" or
            sum(row.get("event") == "block_writer_started" for row in journal) != 1):
        raise RuntimeError("original GD11 writer is not preserved as ambiguous")
    old_intent = json.loads(PINNED["old_intent"][0].read_text(encoding="utf-8"))
    if old_intent.get("stage") != 11:
        raise RuntimeError("original GD11 writer intent differs")
    status = json.loads(PINNED["GD11ST42"][0].read_text(encoding="utf-8"))
    next_status = json.loads(PINNED["GDNEXT75"][0].read_text(encoding="utf-8"))
    backup = json.loads(PINNED["exports13"][0].read_text(encoding="utf-8"))
    manifest = json.loads((CANDIDATE / "manifest.json").read_text(encoding="utf-8"))
    if (status.get("GDBLOCK") != 42 or status.get("flash_writer_used") is not False or
            next_status.get("GDNEXT") != 75 or next_status.get("flash_writer_used") is not False or
            backup.get("visible_archive_exports_match") != 13 or
            backup.get("directory_unchanged") is not True or
            backup.get("flash_writer_used") is not False or
            manifest.get("scope") != "offline recovery candidate; hardware disabled" or
            manifest.get("stage") != 11 or manifest.get("target_bytes") != 256 or
            manifest.get("program_sha256") != PINNED["GDR11v2"][1]):
        raise RuntimeError("GD11 recovery evidence or candidate metadata differs")
    for label, result, folder in (("GD11ST42", status, GD11ST),
                                  ("GDNEXT75", next_status, GDNEXT)):
        screen = Path(result.get("screenshot", ""))
        if (screen.resolve().parent != folder.resolve() or
                sha(screen) != result.get("screenshot_sha256")):
            raise RuntimeError(f"{label} screenshot differs")
    return {label: expected for label, (_, expected) in PINNED.items()}


def checked(observation: Observation, name: str, status: int,
            program: str, now: float) -> None:
    if (observation.name != name or observation.status != status or
            observation.program_sha256 != program or
            len(observation.screenshot_sha256) != 64 or
            not 0 <= now - observation.captured_at <= MAX_AGE_SECONDS):
        raise RuntimeError(f"fresh independent {name}={status} evidence missing")


def fsync_create(path: Path, value: dict) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())


def run(backend: Backend, output: Path,
        *, now: float | Callable[[], float] | None = None) -> dict:
    pinned = verify_static()
    if output.exists():
        raise RuntimeError("GDR11 recovery already claimed; never replay")
    if backend.identity_sha256() != IDENTITY:
        raise RuntimeError("device identity differs from pinned GD11 evidence")
    output.mkdir(parents=True, exist_ok=False)
    clock = time.time if now is None else now if callable(now) else lambda: now
    if backend.verify_visible_backup() != 13:
        raise RuntimeError("fresh 13-export backup failed before recovery")
    first = backend.probe("GDNEXT")
    checked(first, "GDNEXT", 75, GDNEXT_PROGRAM, clock())
    second = backend.probe("GDBK11")
    checked(second, "GDBK11", 42, GDBK11_PROGRAM, clock())
    if second.captured_at < first.captured_at:
        raise RuntimeError("independent GDBK11 predates fresh GDNEXT75")
    if backend.verify_visible_backup() != 13:
        raise RuntimeError("fresh backup changed before recovery writer")
    # A large export comparison can consume the entire freshness window.
    if backend.identity_sha256() != IDENTITY:
        raise RuntimeError("device identity changed before recovery writer")
    checked(first, "GDNEXT", 75, GDNEXT_PROGRAM, clock())
    checked(second, "GDBK11", 42, GDBK11_PROGRAM, clock())
    if verify_static() != pinned:
        raise RuntimeError("pinned GD11 recovery evidence changed before writer")
    intent = output / "GDR11-recovery-intent.json"
    fsync_create(intent, {
        "action": "one distinct GDR11 v2 write only",
        "identity_sha256": IDENTITY, "pinned": pinned,
        "fresh_gdnext75": first.__dict__, "fresh_gdbk11_42": second.__dict__,
        "backup_exports": 13,
    })
    try:
        writer_started = clock()
        result = backend.run_writer(PINNED["GDR11v2"][0])
        if result != "NATIVE 42":
            raise RuntimeError("GDR11 recovery writer did not report NATIVE 42")
        post = backend.probe("GDNEXT")
        checked(post, "GDNEXT", 76, GDNEXT_PROGRAM, clock())
        if post.captured_at < writer_started:
            raise RuntimeError("postflight GDNEXT76 predates recovery writer")
        if backend.verify_visible_backup() != 13:
            raise RuntimeError("13-export backup changed after recovery")
        if verify_static() != pinned:
            raise RuntimeError("original ambiguous GD11 evidence changed")
        summary = {"writer": result, "postflight_GDNEXT": 76,
                   "pre_and_post_backup_exports": 13,
                   "original_ambiguous_evidence_preserved": True,
                   "scope": "injected offline backend only; no physical transport"}
        fsync_create(output / "result.json", summary)
        return summary
    except Exception as exc:
        try:
            original_ok = verify_static() == pinned
        except Exception:
            original_ok = False
        fsync_create(output / "failure.json", {"error": str(exc),
                                                 "original_evidence_unchanged": original_ok})
        if not original_ok:
            raise RuntimeError("original ambiguous GD11 evidence changed after failure") from exc
        raise


class FakeBackend:
    def __init__(self, *, statuses: tuple[int, int, int] = (75, 42, 76),
                 backup: int = 13, delay: int = 0, fail_writer: bool = False,
                 identity: str = IDENTITY):
        self.statuses = list(statuses)
        self.backup = backup
        self.delay = delay
        self.fail_writer = fail_writer
        self.identity = identity
        self.writes = 0
        self.probes = 0

    def identity_sha256(self) -> str:
        return self.identity

    def verify_visible_backup(self) -> int:
        return self.backup

    def probe(self, name: str) -> Observation:
        status = self.statuses.pop(0)
        self.probes += 1
        return Observation(name, status, GDBK11_PROGRAM if name == "GDBK11" else
                           GDNEXT_PROGRAM, "a" * 64,
                           (1005 if self.probes == 3 else 1000 + self.probes) - self.delay)

    def run_writer(self, program: Path) -> str:
        if sha(program) != PINNED["GDR11v2"][1]:
            raise RuntimeError("writer artifact differs")
        self.writes += 1
        if self.fail_writer:
            raise TimeoutError("synthetic ambiguous writer")
        return "NATIVE 42"


def self_test() -> dict:
    verify_static()
    with tempfile.TemporaryDirectory(prefix="gd11-offline-candidate-",
                                     dir=ROOT / ".build") as folder:
        base = Path(folder)
        ok = FakeBackend()
        result = run(ok, base / "ok", now=1005)
        if result["postflight_GDNEXT"] != 76 or ok.writes != 1:
            raise RuntimeError("fake success did not complete once")
        try:
            run(ok, base / "ok", now=1005)
        except RuntimeError as exc:
            if "never replay" not in str(exc) or ok.writes != 1:
                raise
        else:
            raise RuntimeError("replay was accepted")
        cases = (("stale", FakeBackend(delay=400)),
                 ("identity", FakeBackend(identity="0" * 64)),
                 ("wrong-block", FakeBackend(statuses=(75, 43, 76))),
                 ("backup", FakeBackend(backup=12)),
                 ("postflight", FakeBackend(statuses=(75, 42, 75))),
                 ("ambiguous", FakeBackend(fail_writer=True)))
        for label, fake in cases:
            try:
                run(fake, base / label, now=1005)
            except (RuntimeError, TimeoutError):
                expected = 1 if label in ("ambiguous", "postflight") else 0
                if fake.writes != expected:
                    raise RuntimeError(f"{label} called writer unexpectedly")
                if label in ("ambiguous", "postflight") and not (base / label /
                                                       "GDR11-recovery-intent.json").is_file():
                    raise RuntimeError("ambiguous writer lacked durable intent")
            else:
                raise RuntimeError(f"{label} was accepted")
        current = [1005.0]

        class SlowBackup(FakeBackend):
            def __init__(self):
                super().__init__()
                self.backup_calls = 0

            def verify_visible_backup(self) -> int:
                self.backup_calls += 1
                if self.backup_calls == 2:
                    current[0] += 301
                return 13

        slow = SlowBackup()
        try:
            run(slow, base / "slow-backup", now=lambda: current[0])
        except RuntimeError as exc:
            if "fresh independent GDNEXT=75" not in str(exc) or slow.writes:
                raise
        else:
            raise RuntimeError("stale evidence after backup was accepted")
        original = PINNED["GD11ST42"]
        PINNED["GD11ST42"] = (original[0], "0" * 64)
        try:
            try:
                run(FakeBackend(), base / "tampered-pin", now=1005)
            except RuntimeError as exc:
                if "pinned GD11ST42 evidence changed" not in str(exc):
                    raise
            else:
                raise RuntimeError("tampered pinned evidence was accepted")
        finally:
            PINNED["GD11ST42"] = original
    return {"fake_success": True, "replay_refused": True,
            "stale_identity_wrong_block_backup_refused_before_writer": True,
            "tampered_pin_refused": True,
            "slow_backup_invalidated_fresh_probes": True,
            "ambiguous_and_postflight_failure_kept_intent": True,
            "scope": "offline fake backend only"}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    print(json.dumps(self_test() if args.self_test else
                     {"pinned": verify_static(), "physical_mode": False}, indent=2))
