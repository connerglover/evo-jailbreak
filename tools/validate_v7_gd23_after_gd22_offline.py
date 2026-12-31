"""GD23 disposable guest and refusal controls from the pinned GD22 boundary."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT
from validate_resident_v7_desktop_guest import PERSISTENT, SIGNED
from validate_v7_after_gd12_offline import GuestStageBackend, FakeStageBackend
import run_gd11_recovery_candidate as original
import run_v7_after_gd12_offline as continuation
import run_resident_v7_usb as v7


SOURCE = ROOT / ".build/v7-gd22-after-gd21-zm6xff8n/success/evidence/working.flash"
SOURCE_SHA256 = "7807d0d8a2b67370db1b6f56f62e88fe8900df1b8fb09ab59e18bdc034e482b7"


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def main() -> dict:
    if continuation.PHYSICAL_CONTINUATION_ENABLED:
        raise RuntimeError("physical GD23 continuation unexpectedly enabled")
    source = SOURCE.read_bytes()
    if digest(source) != SOURCE_SHA256:
        raise RuntimeError("saved post-GD22 guest flash differs")
    parent_before = continuation.digest(continuation.stage_output(22) / "boundary.json")
    if parent_before != continuation.REVIEWED_PARENT_SHA256[23] or \
            continuation.reviewed_parent(23)["sha256"] != parent_before:
        raise RuntimeError("physical GD22 predecessor chain differs")
    original_before = original.verify_static()
    item = v7.package()["by_index"][23]
    target = 16 + int(item["target_vma"], 16)
    wanted = (v7.PACKAGE / "GCFIXD.data.bin").read_bytes()[23 * 256:24 * 256]
    if source[target:target + 256] != b"\xff" * 256 or digest(wanted) != item["content_sha256"]:
        raise RuntimeError("GD23 target is not the packaged erased block")
    base = Path(tempfile.mkdtemp(prefix="v7-gd23-after-gd22-", dir=ROOT / ".build"))
    fixture = base / "source.flash"
    fixture.write_bytes(source)
    used = []

    def factory(evidence, index, package):
        backend = GuestStageBackend(evidence, index, package, fixture)
        used.append(backend)
        return backend

    success = base / "success"
    result = continuation.run_stage(23, success, factory)
    backend = used[0]
    after = backend.flash.read_bytes()
    if (result.get("GDNEXT") != 88 or
            after[target:target + 256] != wanted or
            after[PERSISTENT.start:target] != source[PERSISTENT.start:target] or
            after[target + 256:PERSISTENT.stop] != source[target + 256:PERSISTENT.stop] or
            after[SIGNED] != source[SIGNED] or backend.ram_python_names() or
            not (success / "claim.json").is_file() or
            not (success / "boundary.json").is_file() or
            not all(op in backend.operations for op in
                    ("--list-files", "--keys", "--key", "--screenshot", "--delete-file"))):
        raise RuntimeError("GD23 guest flash or transport boundary differs")
    observations = [*result["preflight"], result["writer_result"], result["postflight"]]
    screens = {key: Path(row["screen"]) for key, row in zip(
        ("status_pre", "block", "writer", "status_post"), observations)}

    def rejected(label: str, **options):
        created = []
        def fake_factory(evidence, index, package):
            trial = FakeStageBackend(evidence, index, package, screens, **options)
            created.append(trial)
            return trial
        try:
            continuation.run_stage(23, base / label, fake_factory)
        except (RuntimeError, TimeoutError):
            pass
        else:
            raise RuntimeError(f"{label} was accepted")
        return created[0] if created else None

    for label, options in (("wrong-status", {"status": 86}),
                           ("wrong-block", {"block": 43}),
                           ("wrong-backup", {"backup": 12}),
                           ("changed-backup", {"changed_backup": True}),
                           ("stale", {"stale": True}),
                           ("wrong-device", {"identity": "0" * 64})):
        trial = rejected(label, **options)
        if trial and trial.writes:
            raise RuntimeError(f"{label} reached GD23 writer")
    ambiguous = rejected("ambiguous", ambiguous=True)
    if ambiguous.writes != 1 or not (base / "ambiguous" / "claim.json").is_file() or \
            (base / "ambiguous" / "boundary.json").exists():
        raise RuntimeError("ambiguous GD23 result lost its one-use claim")
    try:
        continuation.run_stage(23, success, factory)
    except RuntimeError as exc:
        if "new disposable" not in str(exc):
            raise RuntimeError("GD23 replay refused for another reason") from exc
    else:
        raise RuntimeError("GD23 output replay was accepted")
    saved_pin = continuation.REVIEWED_PARENT_SHA256[23]
    continuation.REVIEWED_PARENT_SHA256[23] = "0" * 64
    try:
        try:
            continuation.reviewed_parent(23)
        except RuntimeError as exc:
            if "exact preceding" not in str(exc):
                raise RuntimeError("wrong GD22 pin refused for another reason") from exc
        else:
            raise RuntimeError("wrong GD22 pin was accepted")
    finally:
        continuation.REVIEWED_PARENT_SHA256[23] = saved_pin
    try:
        continuation.reviewed_parent(24)
    except RuntimeError as exc:
        if "not reviewed/pinned" not in str(exc):
            raise RuntimeError("GD24 parent refused for another reason") from exc
    else:
        raise RuntimeError("GD24 ran without a reviewed GD23 certificate")
    if (continuation.digest(continuation.stage_output(22) / "boundary.json") != parent_before or
            original.verify_static() != original_before):
        raise RuntimeError("physical GD22 or original GD11 evidence changed")
    outside = [offset for offset, (before_byte, after_byte) in enumerate(zip(source, after))
               if before_byte != after_byte and
               not (PERSISTENT.start <= offset < PERSISTENT.stop)]
    summary = {"scope": "GD23 disposable guest and fake controls; no COM4",
               "GDNEXT_pre": 87, "GDBK23": 42, "NATIVE": 42,
               "GDNEXT_post": 88, "backup_exports": 13,
               "persistent_archive_delta": "exactly GD23 256-byte block",
               "signed_region_unchanged": True,
               "guest_flash_outside_persistent_changed_bytes": len(outside),
               "guest_flash_outside_persistent_first_change": outside[0] if outside else None,
               "wrong_parent_preflight_backup_identity_stale_refused": True,
               "ambiguous_intent_preserved": True,
               "GD24_requires_new_parent_pin": True,
               "guest_limits": ["device info and 13 exports use pinned guest fixture",
                                "RAM deletion is modeled by guest bridge",
                                "physical serial timing is untested"],
               "evidence_dir": str(success / "evidence")}
    (base / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                        encoding="utf-8")
    return summary


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
