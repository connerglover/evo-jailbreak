"""Read-only GD12 parent gate for a future distinct GDR11 recovery boundary.

The original ambiguous GD11 journal remains immutable. This module accepts
only a separate, fixed one-use recovery claim and boundary certificate. The
CLI has no COM4 transport or writer. --self-test uses synthetic certificates
and disposable emulator screenshots; it is not hardware validation. Passing
this historical parent gate does not authorize GD12: a separate fresh live
device preflight, backup, and writer guard must still run before any write.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import time

from audit_launcher_registry import ROOT
from resident_block_ocr import decode_block
from resident_status_ocr import decode as decode_status
from validate_gd11_recovery_writer import native_result
import run_gd11_recovery_candidate as recovery
import run_resident_v7_usb as v7


CLAIM = recovery.ORIGINAL / "GD11-recovery-one-use-claim.json"
CERTIFICATE = recovery.ORIGINAL / "GD11-recovery-boundary.json"
KIND = "distinct_GDR11_recovery_boundary_v1"
RECOVERY_OUTPUT = recovery.BASE / "v7-gd11-distinct-recovery-2026-12-30-a"
MAX_PROBE_AGE = 300
EVIDENCE_MARKER_NAME = "GD11-recovery-evidence-claim.json"
PREFLIGHT_STATUS_SCREEN = ROOT / ".build/v7-GD11-desktop-guest-2u9qtw9x/v7-GD11-preflight-status-79b62ec74dde4e8fad298ebad3371bb1-result.png"
PREFLIGHT_BLOCK_SCREEN = ROOT / ".build/v7-block-prefix-d8nq8lvl/block-probe-e90934dae6da48f79431621b31bdf2cb-result.png"
WRITER_SCREEN = ROOT / ".build/v7-GD11-recovery-writer-t87fta3j/erased/gd11-recovery-erased-ff0f39e83b9d4fbc852cfebd2d23e630-result.png"
POST_SCREEN = ROOT / ".build/v7-GD11-recovery-status-iwyo3r0s/complete/gd11-recovery-complete-46b2f7c749a84507b77c1d4e14a03597-result.png"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def observation(value: dict, name: str, expected: int, program: str,
                folder: Path, *, after: float = 0) -> float:
    screen = Path(value.get("screen", ""))
    at = value.get("captured_at")
    if (value.get("name") != name or value.get("value") != expected or
            value.get("program_sha256") != program or
            value.get("before_run") is not True or
            value.get("result_captured") is not True or
            not screen.is_file() or screen.resolve().parent != folder.resolve() or
            sha(screen) != value.get("screen_sha256") or
            type(at) not in (int, float) or
            at < after):
        raise RuntimeError(f"{name}={expected} result screen is missing or tampered")
    decoded = (native_result(screen) if name == "GDR11" else
               decode_block(screen) if name == "GDBK11" else decode_status(screen))
    if decoded != expected:
        raise RuntimeError(f"{name} screenshot does not show {expected}")
    return float(at)


def checked_transport_events(path: Path, observations: list[dict]) -> None:
    """Bind each screenshot to a unique transfer, run, and capture event triplet."""
    if not path.is_file():
        raise RuntimeError("recovery transport event log is missing")
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    if (sum(row.get("event") == "before_run" for row in rows) != len(observations) or
            sum(row.get("event") == "result_captured" for row in rows) != len(observations)):
        raise RuntimeError("recovery transport contains an extra or missing run/result")
    last = -1
    labels: set[str] = set()
    for item in observations:
        captures = [(i, row) for i, row in enumerate(rows)
                    if row.get("event") == "result_captured" and
                    row.get("screenshot") == item["screen"] and
                    row.get("sha256") == item["screen_sha256"]]
        if len(captures) != 1:
            raise RuntimeError("recovery result lacks one matching transport capture")
        capture_index, capture = captures[0]
        label = capture.get("label")
        if not isinstance(label, str) or not label or label in labels:
            raise RuntimeError("recovery transport label is missing or reused")
        labels.add(label)
        transfer = [(i, row) for i, row in enumerate(rows)
                    if row.get("event") == "before_transfer" and
                    row.get("label") == label]
        run = [i for i, row in enumerate(rows)
               if row.get("event") == "before_run" and row.get("label") == label]
        all_captures = [i for i, row in enumerate(rows)
                        if row.get("event") == "result_captured" and
                        row.get("label") == label]
        if (len(transfer) != 1 or len(run) != 1 or
                all_captures != [capture_index] or
                transfer[0][1].get("sha256") != item["program_sha256"] or
                not last < transfer[0][0] < run[0] < capture_index):
            raise RuntimeError("recovery transfer/run/capture chronology differs")
        last = capture_index


def validate(certificate: Path = CERTIFICATE, claim: Path = CLAIM,
             *, now: float | None = None, fake_fixture: bool = False,
             fake_evidence_dir: Path | None = None) -> dict:
    if fake_evidence_dir is not None and not fake_fixture:
        raise RuntimeError("evidence directory override is test-only")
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
    evidence_dir = (fake_evidence_dir if fake_fixture and fake_evidence_dir is not None
                    else claim.parent if fake_fixture else RECOVERY_OUTPUT)
    marker = evidence_dir / EVIDENCE_MARKER_NAME
    if not marker.is_file():
        raise RuntimeError("distinct recovery evidence marker is missing")
    marker_hash = sha(marker)
    marker_body = json.loads(marker.read_text(encoding="utf-8"))
    common = {"original_journal_sha256": original_journal,
              "original_intent_sha256": original_intent,
              "device_identity_sha256": recovery.IDENTITY,
              "package_sha256": v7.ZIP_SHA256,
              "writer_sha256": pinned["GDR11v2"]}
    if (boundary.get("kind") != KIND or
            any(boundary.get(key) != value or intent.get(key) != value
                for key, value in common.items()) or
            boundary.get("recovery_claim_sha256") != sha(claim) or
            boundary.get("recovery_evidence_marker_sha256") != marker_hash or
            intent.get("evidence_marker_sha256") != marker_hash or
            marker_body != {key: value for key, value in intent.items()
                            if key != "evidence_marker_sha256"} or
            boundary.get("recovery_evidence_dir") != str(
                evidence_dir.resolve()) or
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
    first_at = observation(probes[0], "GDNEXT", 75,
                           recovery.GDNEXT_PROGRAM, evidence_dir)
    second_at = observation(probes[1], "GDBK11", 42,
                            recovery.GDBK11_PROGRAM, evidence_dir,
                            after=first_at)
    writer_start = boundary.get("writer_started_at")
    if (type(writer_start) not in (int, float) or
            not 0 <= writer_start - first_at <= MAX_PROBE_AGE or
            not 0 <= writer_start - second_at <= MAX_PROBE_AGE):
        raise RuntimeError("GDR11 preflight probe timing differs")
    writer_at = observation(boundary.get("writer_result", {}), "GDR11", 42,
                            pinned["GDR11v2"], evidence_dir,
                            after=writer_start)
    post_at = observation(boundary.get("postflight", {}), "GDNEXT", 76,
                          recovery.GDNEXT_PROGRAM, evidence_dir,
                          after=writer_at)
    if post_at > current:
        raise RuntimeError("recovery certificate result is from the future")
    checked_transport_events(evidence_dir / "events.jsonl",
                             [*probes, boundary["writer_result"],
                              boundary["postflight"]])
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
            "scope": "historical parent only; require fresh live GD12 preflight before writer"}


def self_test() -> dict:
    recovery.verify_static()
    if (native_result(WRITER_SCREEN) != 42 or
            decode_status(POST_SCREEN) != 76 or
            decode_status(PREFLIGHT_STATUS_SCREEN) != 75 or
            decode_block(PREFLIGHT_BLOCK_SCREEN) != 42):
        raise RuntimeError("disposable emulator screen fixtures changed")
    with tempfile.TemporaryDirectory(prefix="gd12-parent-fake-", dir=ROOT / ".build") as name:
        folder = Path(name)
        status = folder / "status75.png"
        block = folder / "block42.png"
        writer = folder / "writer.png"
        post = folder / "post.png"
        shutil.copyfile(PREFLIGHT_STATUS_SCREEN, status)
        shutil.copyfile(PREFLIGHT_BLOCK_SCREEN, block)
        shutil.copyfile(WRITER_SCREEN, writer)
        shutil.copyfile(POST_SCREEN, post)
        claim = folder / "GD11-recovery-one-use-claim.json"
        cert = folder / "GD11-recovery-boundary.json"
        marker = folder / EVIDENCE_MARKER_NAME
        events = folder / "events.jsonl"
        pins = recovery.verify_static()
        common = {"original_journal_sha256": pins["journal"],
                  "original_intent_sha256": pins["old_intent"],
                  "device_identity_sha256": recovery.IDENTITY,
                  "package_sha256": v7.ZIP_SHA256,
                  "writer_sha256": pins["GDR11v2"]}
        probes = [{"name": "GDNEXT", "value": 75,
                   "program_sha256": recovery.GDNEXT_PROGRAM,
                   "screen": str(status), "screen_sha256": sha(status),
                   "before_run": True, "result_captured": True,
                   "captured_at": 1001.0},
                  {"name": "GDBK11", "value": 42,
                   "program_sha256": recovery.GDBK11_PROGRAM,
                   "screen": str(block), "screen_sha256": sha(block),
                   "before_run": True, "result_captured": True,
                   "captured_at": 1002.0}]
        marker.write_text(json.dumps({**common, "probes": probes}), encoding="utf-8")
        claim.write_text(json.dumps({**common, "probes": probes,
                                     "evidence_marker_sha256": sha(marker)}),
                         encoding="utf-8")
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
                "recovery_evidence_marker_sha256": sha(marker),
                "recovery_evidence_dir": str(folder.resolve()),
                "writer_started_at": 1002.5,
                "writer_result": writer_result, "postflight": postflight,
                "GDNEXT": 76, "archive_exports": 13}
        rows = []
        for label, item in zip(("status75", "block42", "writer42", "status76"),
                               [*probes, writer_result, postflight]):
            rows.extend([{"event": "before_transfer", "label": label,
                          "sha256": item["program_sha256"]},
                         {"event": "before_run", "label": label},
                         {"event": "result_captured", "label": label,
                          "screenshot": item["screen"],
                          "sha256": item["screen_sha256"]}])
        events.write_text("".join(json.dumps(row) + "\n" for row in rows),
                          encoding="utf-8")

        def rejected(label: str, changed: dict | None = None,
                     *, clock: float = 1005.0, remove_claim: bool = False,
                     tamper_screen: bool = False,
                     tamper_post: bool = False,
                     tamper_claim: bool = False,
                     tamper_preflight: bool = False,
                     tamper_events: bool = False,
                     extra_run: bool = False,
                     extra_result: bool = False,
                     remove_marker: bool = False) -> None:
            cert.write_text(json.dumps(good if changed is None else changed),
                            encoding="utf-8")
            saved = claim.read_bytes()
            saved_events = events.read_bytes()
            saved_marker = marker.read_bytes()
            if remove_claim:
                claim.unlink()
            if remove_marker:
                marker.unlink()
            if tamper_screen:
                writer.write_bytes(b"tampered")
            if tamper_post:
                post.write_bytes(b"tampered")
            if tamper_claim:
                claim.write_bytes(saved + b" ")
            if tamper_preflight:
                block.write_bytes(b"tampered")
            if tamper_events:
                events.write_text("".join(json.dumps(row) + "\n" for row in rows
                                          if not (row.get("event") == "before_run" and
                                                  row.get("label") == "block42")),
                                  encoding="utf-8")
            if extra_run or extra_result:
                extra = ({"event": "before_run", "label": "replay"} if extra_run else
                         {"event": "result_captured", "label": "replay",
                          "screenshot": str(writer), "sha256": sha(writer)})
                events.write_bytes(saved_events + (json.dumps(extra) + "\n").encode())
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
                if tamper_preflight:
                    shutil.copyfile(PREFLIGHT_BLOCK_SCREEN, block)
                if tamper_events or extra_run or extra_result:
                    events.write_bytes(saved_events)
                if remove_marker:
                    marker.write_bytes(saved_marker)

        cert.write_text(json.dumps(good), encoding="utf-8")
        if validate(cert, claim, now=1005.0, fake_fixture=True)["GDNEXT"] != 76:
            raise RuntimeError("valid fake parent was refused")
        if validate(cert, claim, now=100000.0, fake_fixture=True)["GDNEXT"] != 76:
            raise RuntimeError("historical recovery boundary expired")
        rejected("device", {**good, "device_identity_sha256": "0" * 64})
        rejected("package", {**good, "package_sha256": "0" * 64})
        rejected("old journal", {**good, "original_journal_sha256": "0" * 64})
        rejected("missing claim", remove_claim=True)
        rejected("missing marker", remove_marker=True)
        rejected("changed claim", tamper_claim=True)
        rejected("stale at writer start", {**good, "writer_started_at": 1400.0})
        rejected("screen", tamper_screen=True)
        rejected("postflight screen", tamper_post=True)
        rejected("preflight screen", tamper_preflight=True)
        rejected("transport events", tamper_events=True)
        rejected("extra recovery run", extra_run=True)
        rejected("extra recovery result", extra_result=True)
        rejected("wrong evidence directory", {**good,
                 "recovery_evidence_dir": str(folder.parent.resolve())})
        rejected("wrong writer", {**good, "writer_sha256": "0" * 64})
        rejected("missing postflight", {**good, "GDNEXT": 75})
    return {"fake_boundary_accepted": True,
            "historical_boundary_accepted_later": True,
            "wrong_device_package_old_evidence_refused": True,
            "missing_marker_claim_stale_at_write_tampered_screens_events_replays_refused": True,
            "scope": "offline fake certificate only"}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    print(json.dumps(self_test() if args.self_test else validate(), indent=2))
