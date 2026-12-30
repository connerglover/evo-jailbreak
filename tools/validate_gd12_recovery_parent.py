"""Read-only GD12 parent gate for a future distinct GDR11 recovery boundary.

The original ambiguous GD11 journal remains immutable. This module accepts
only a separate, fixed one-use recovery claim and boundary certificate. The
CLI has no COM4 transport or writer. --self-test uses synthetic certificates
and disposable emulator screenshots; it is not hardware validation.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import time

from audit_launcher_registry import ROOT
from resident_status_ocr import decode as decode_status
from validate_gd11_recovery_writer import native_result
import run_gd11_recovery_candidate as recovery
import run_resident_v7_usb as v7


CLAIM = recovery.ORIGINAL / "GD11-recovery-one-use-claim.json"
CERTIFICATE = recovery.ORIGINAL / "GD11-recovery-boundary.json"
KIND = "distinct_GDR11_recovery_boundary_v1"
RECOVERY_OUTPUT = recovery.BASE / "v7-gd11-distinct-recovery-2026-12-30-a"
MAX_AGE_SECONDS = 300
WRITER_SCREEN = ROOT / ".build/v7-GD11-recovery-writer-t87fta3j/erased/gd11-recovery-erased-ff0f39e83b9d4fbc852cfebd2d23e630-result.png"
POST_SCREEN = ROOT / ".build/v7-GD11-recovery-status-iwyo3r0s/complete/gd11-recovery-complete-46b2f7c749a84507b77c1d4e14a03597-result.png"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def observation(value: dict, name: str, expected: int, program: str,
                folder: Path, now: float, *, after: float = 0) -> float:
    screen = Path(value.get("screen", ""))
    at = value.get("captured_at")
    if (value.get("name") != name or value.get("value") != expected or
            value.get("program_sha256") != program or
            value.get("before_run") is not True or
            value.get("result_captured") is not True or
            not screen.is_file() or screen.resolve().parent != folder.resolve() or
            sha(screen) != value.get("screen_sha256") or
            type(at) not in (int, float) or
            not after <= at <= now or now - at > MAX_AGE_SECONDS):
        raise RuntimeError(f"{name}={expected} result screen is missing, stale, or tampered")
    decoded = native_result(screen) if name == "GDR11" else decode_status(screen)
    if decoded != expected:
        raise RuntimeError(f"{name} screenshot does not show {expected}")
    return float(at)


def validate(certificate: Path = CERTIFICATE, claim: Path = CLAIM,
             *, now: float | None = None, fake_fixture: bool = False) -> dict:
    if not fake_fixture and (certificate.resolve() != CERTIFICATE.resolve() or
                             claim.resolve() != CLAIM.resolve()):
        raise RuntimeError("GD12 requires the fixed recovery boundary and claim")
    if not certificate.is_file() or not claim.is_file():
        raise RuntimeError("distinct GDR11 recovery certificate or one-use intent is missing")
    pinned = recovery.verify_static()
    original_journal = pinned["journal"]
    original_intent = pinned["old_intent"]
    boundary = json.loads(certificate.read_text(encoding="utf-8"))
    intent = json.loads(claim.read_text(encoding="utf-8"))
    current = time.time() if now is None else now
    common = {"original_journal_sha256": original_journal,
              "original_intent_sha256": original_intent,
              "device_identity_sha256": recovery.IDENTITY,
              "package_sha256": v7.ZIP_SHA256,
              "writer_sha256": pinned["GDR11v2"]}
    if (boundary.get("kind") != KIND or
            any(boundary.get(key) != value or intent.get(key) != value
                for key, value in common.items()) or
            boundary.get("recovery_claim_sha256") != sha(claim) or
            boundary.get("recovery_evidence_dir") != str(
                (claim.parent if fake_fixture else RECOVERY_OUTPUT).resolve()) or
            boundary.get("GDNEXT") != 76 or
            boundary.get("archive_exports") != 13):
        raise RuntimeError("GDR11 boundary identity, package, or backup differs")
    probes = intent.get("probes")
    if (not isinstance(probes, list) or len(probes) != 2 or
            [(row.get("name"), row.get("value"), row.get("program_sha256"))
             for row in probes] !=
            [("GDNEXT", 75, recovery.GDNEXT_PROGRAM),
             ("GDBK11", 42, recovery.GDBK11_PROGRAM)] or
            any(row.get("before_run") is not True or
                row.get("result_captured") is not True for row in probes)):
        raise RuntimeError("GDR11 claim lacks fresh independent preflight probes")
    first_at, second_at = (row.get("captured_at") for row in probes)
    if (not all(type(at) in (int, float) for at in (first_at, second_at)) or
            not all(0 <= current - at <= MAX_AGE_SECONDS
                    for at in (first_at, second_at)) or
            first_at > second_at):
        raise RuntimeError("GDR11 preflight probe timing differs")
    evidence_dir = claim.parent if fake_fixture else RECOVERY_OUTPUT
    writer_at = observation(boundary.get("writer_result", {}), "GDR11", 42,
                            pinned["GDR11v2"], evidence_dir, current,
                            after=second_at)
    post_at = observation(boundary.get("postflight", {}), "GDNEXT", 76,
                          recovery.GDNEXT_PROGRAM, evidence_dir, current,
                          after=writer_at)
    if recovery.verify_static() != pinned:
        raise RuntimeError("original ambiguous GD11 journal or intent changed")
    return {"parent_kind": KIND,
            "parent_certificate_sha256": sha(certificate),
            "recovery_claim_sha256": sha(claim),
            "device_identity_sha256": recovery.IDENTITY,
            "package_sha256": v7.ZIP_SHA256,
            "GDNEXT": 76, "archive_exports": 13,
            "writer_captured_at": writer_at,
            "postflight_captured_at": post_at,
            "original_GD11_journal_untouched": True,
            "scope": "read-only parent reconciliation; no GD12 writer"}


def self_test() -> dict:
    recovery.verify_static()
    if native_result(WRITER_SCREEN) != 42 or decode_status(POST_SCREEN) != 76:
        raise RuntimeError("disposable emulator screen fixtures changed")
    with tempfile.TemporaryDirectory(prefix="gd12-parent-fake-", dir=ROOT / ".build") as name:
        folder = Path(name)
        writer = folder / "writer.png"
        post = folder / "post.png"
        shutil.copyfile(WRITER_SCREEN, writer)
        shutil.copyfile(POST_SCREEN, post)
        claim = folder / "GD11-recovery-one-use-claim.json"
        cert = folder / "GD11-recovery-boundary.json"
        pins = recovery.verify_static()
        common = {"original_journal_sha256": pins["journal"],
                  "original_intent_sha256": pins["old_intent"],
                  "device_identity_sha256": recovery.IDENTITY,
                  "package_sha256": v7.ZIP_SHA256,
                  "writer_sha256": pins["GDR11v2"]}
        probes = [{"name": "GDNEXT", "value": 75,
                   "program_sha256": recovery.GDNEXT_PROGRAM,
                   "before_run": True, "result_captured": True,
                   "captured_at": 1001.0},
                  {"name": "GDBK11", "value": 42,
                   "program_sha256": recovery.GDBK11_PROGRAM,
                   "before_run": True, "result_captured": True,
                   "captured_at": 1002.0}]
        claim.write_text(json.dumps({**common, "probes": probes}), encoding="utf-8")
        writer_result = {"name": "GDR11", "value": 42,
                         "program_sha256": pins["GDR11v2"], "screen": str(writer),
                         "screen_sha256": sha(writer), "captured_at": 1003.0,
                         "before_run": True, "result_captured": True}
        postflight = {"name": "GDNEXT", "value": 76,
                      "program_sha256": recovery.GDNEXT_PROGRAM,
                      "screen": str(post), "screen_sha256": sha(post),
                      "captured_at": 1004.0, "before_run": True,
                      "result_captured": True}
        good = {**common, "kind": KIND,
                "recovery_claim_sha256": sha(claim),
                "recovery_evidence_dir": str(folder.resolve()),
                "writer_result": writer_result, "postflight": postflight,
                "GDNEXT": 76, "archive_exports": 13}

        def rejected(label: str, changed: dict | None = None,
                     *, clock: float = 1005.0, remove_claim: bool = False,
                     tamper_screen: bool = False,
                     tamper_post: bool = False,
                     tamper_claim: bool = False) -> None:
            cert.write_text(json.dumps(good if changed is None else changed),
                            encoding="utf-8")
            saved = claim.read_bytes()
            if remove_claim:
                claim.unlink()
            if tamper_screen:
                writer.write_bytes(b"tampered")
            if tamper_post:
                post.write_bytes(b"tampered")
            if tamper_claim:
                claim.write_bytes(saved + b" ")
            try:
                validate(cert, claim, now=clock, fake_fixture=True)
            except (RuntimeError, ValueError):
                pass
            else:
                raise RuntimeError(f"{label} certificate was accepted")
            finally:
                if remove_claim:
                    claim.write_bytes(saved)
                if tamper_screen:
                    shutil.copyfile(WRITER_SCREEN, writer)
                if tamper_post:
                    shutil.copyfile(POST_SCREEN, post)
                if tamper_claim:
                    claim.write_bytes(saved)

        cert.write_text(json.dumps(good), encoding="utf-8")
        if validate(cert, claim, now=1005.0, fake_fixture=True)["GDNEXT"] != 76:
            raise RuntimeError("valid fake parent was refused")
        rejected("device", {**good, "device_identity_sha256": "0" * 64})
        rejected("package", {**good, "package_sha256": "0" * 64})
        rejected("old journal", {**good, "original_journal_sha256": "0" * 64})
        rejected("missing claim", remove_claim=True)
        rejected("changed claim", tamper_claim=True)
        rejected("stale", clock=1400.0)
        rejected("screen", tamper_screen=True)
        rejected("postflight screen", tamper_post=True)
        rejected("wrong evidence directory", {**good,
                 "recovery_evidence_dir": str(folder.parent.resolve())})
        rejected("wrong writer", {**good, "writer_sha256": "0" * 64})
        rejected("missing postflight", {**good, "GDNEXT": 75})
    return {"fake_boundary_accepted": True,
            "wrong_device_package_old_evidence_refused": True,
            "missing_changed_claim_stale_tampered_screens_no_GDNEXT76_refused": True,
            "scope": "offline fake certificate only"}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    print(json.dumps(self_test() if args.self_test else validate(), indent=2))
