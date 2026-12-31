"""Exercise the disabled GD19-bound dispatch design without opening USB."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT
from plan_v7_gd19_dual_dispatch import (GD19_BOUNDARY_SHA, GD19_PATH,
                                        PHYSICAL_DISPATCH_ENABLED, execute_one_fake,
                                        independent_lock, physical_baselines, plan,
                                        read_bundle, sha,
                                        stage_folder)


class FakeTransport:
    fake_only = True

    def __init__(self, baseline: dict[str, bytes], *, fail_writer: bool = False):
        self.baseline = baseline
        self.status_value = 84
        self.fail_writer = fail_writer
        self.written: dict[str, bytes] = {}
        self.export_calls = 0

    def identity_sha256(self) -> str:
        return json.loads((GD19_PATH / "boundary.json").read_text())["device_identity_sha256"]

    def ram_python_names(self) -> list[str]:
        return []

    def export_all(self) -> dict[str, bytes]:
        self.export_calls += 1
        return dict(self.baseline)

    def status(self) -> int:
        return self.status_value

    def block_erased(self, stage: dict) -> bool:
        return stage["id"] not in self.written

    def block_sha256(self, stage: dict) -> str:
        return sha(self.written.get(stage["id"], b"\xff" * stage["bytes"]))

    def writer(self, stage: dict, program: bytes, expected: bytes) -> int:
        if self.fail_writer:
            raise TimeoutError("simulated transfer result ambiguity")
        if stage["id"] in self.written or not program or len(expected) != 256:
            raise RuntimeError("fake target or program differs")
        self.written[stage["id"]] = expected
        self.status_value += 1
        return 42


def main() -> dict:
    manifest = read_bundle()
    baseline = physical_baselines(manifest)
    output = Path(tempfile.mkdtemp(prefix="v7-gd19-dual-fake-", dir=ROOT / ".build"))
    normal = output / "normal"
    fake = FakeTransport(baseline)
    first = plan(normal, {})
    if first["status"] != "READY_FAKE_ONLY" or first["stage"] != "d:20":
        raise RuntimeError("audited GD19 boundary did not lead to d:20")
    done20 = execute_one_fake(normal, fake, {})
    if (done20["status"] != "AWAIT_REVIEW" or done20["stage"] != "d:20" or
            fake.export_calls < 3 or set(fake.written) != {"d:20"}):
        raise RuntimeError("first stage did not stop for independent certificate review")
    try:
        execute_one_fake(normal, fake, {})
    except RuntimeError as exc:
        if "AWAIT_REVIEW" not in str(exc):
            raise
    else:
        raise RuntimeError("stage d:20 replay reached fake writer")
    reviewed = {"d:20": {"kind": "independent_fake_review_v1", "stage": "d:20",
                           "certificate_sha256": done20["certificate_sha256"],
                           "preflight_sha256": done20["preflight_sha256"],
                           "result_sha256": done20["result_sha256"]}}
    ready21 = plan(normal, reviewed)
    if (ready21["status"] != "READY_FAKE_ONLY" or ready21["stage"] != "d:21" or
            ready21["parent_sha256"] != reviewed["d:20"]["certificate_sha256"]):
        raise RuntimeError("review pin did not bind d:21 to d:20 certificate")
    hash_only = {"d:20": {"kind": "independent_fake_review_v1", "stage": "d:20",
                          "certificate_sha256": done20["certificate_sha256"]}}
    if plan(normal, hash_only)["status"] != "BAD_REVIEW_RECEIPT":
        raise RuntimeError("certificate hash without evidence hashes was accepted")
    done21 = execute_one_fake(normal, fake, reviewed)
    if (done21["status"] != "AWAIT_REVIEW" or done21["stage"] != "d:21" or
            set(fake.written) != {"d:20", "d:21"}):
        raise RuntimeError("reviewed second stage did not stop separately")
    first_claim = stage_folder(normal, 0, manifest["stages"][2]) / "claim.json"
    if (not first_claim.exists() or sha(first_claim.read_bytes()) !=
            json.loads(first_claim.with_name("complete.json").read_text())["claim_sha256"]):
        raise RuntimeError("one-use claim does not bind first completion")

    # A directory and its inside claim can disappear together after a host
    # crash. The separately fsynced sibling lock must still block replay.
    lost_root = output / "lost-stage-folder"
    lost_stage = manifest["stages"][2]
    lost_lock = independent_lock(lost_root, 0, lost_stage)
    lost_lock.write_text("simulated durable lock before directory creation\n")
    if plan(lost_root, {})["status"] != "AMBIGUOUS":
        raise RuntimeError("independent lock did not block lost stage folder")
    try:
        execute_one_fake(lost_root, FakeTransport(baseline), {})
    except RuntimeError as exc:
        if "AMBIGUOUS" not in str(exc):
            raise
    else:
        raise RuntimeError("lost stage folder enabled replay")

    altered_evidence = output / "altered-evidence"
    altered_fake = FakeTransport(baseline)
    receipt = execute_one_fake(altered_evidence, altered_fake, {})
    result_path = altered_evidence / "000-d-20/result.json"
    result_data = json.loads(result_path.read_text())
    result_data["next_status"] = 999
    result_path.write_text(json.dumps(result_data) + "\n")
    if plan(altered_evidence, {"d:20": {
            "kind": "independent_fake_review_v1", "stage": "d:20",
            "certificate_sha256": receipt["certificate_sha256"],
            "preflight_sha256": receipt["preflight_sha256"],
            "result_sha256": receipt["result_sha256"]}})["status"] != "BAD_CERTIFICATE":
        raise RuntimeError("altered receipt evidence was accepted")

    ambiguous_root = output / "ambiguous"
    failed = FakeTransport(baseline, fail_writer=True)
    try:
        execute_one_fake(ambiguous_root, failed, {})
    except TimeoutError:
        pass
    else:
        raise RuntimeError("ambiguous writer unexpectedly completed")
    if (plan(ambiguous_root, {})["status"] != "AMBIGUOUS" or
            failed.written or not (ambiguous_root / "000-d-20/claim.json").is_file()):
        raise RuntimeError("ambiguous writer did not preserve claim and stop")
    try:
        execute_one_fake(ambiguous_root, failed, {})
    except RuntimeError as exc:
        if "AMBIGUOUS" not in str(exc):
            raise
    else:
        raise RuntimeError("ambiguous writer replay reached fake transport")

    drift_root = output / "drift"
    changed = dict(baseline)
    changed["EzDcSave"] = bytes([changed["EzDcSave"][0] ^ 1]) + changed["EzDcSave"][1:]
    drift = FakeTransport(changed)
    try:
        execute_one_fake(drift_root, drift, {})
    except RuntimeError as exc:
        if "export differs" not in str(exc):
            raise
    else:
        raise RuntimeError("changed physical export was accepted")
    if drift_root.exists() or drift.written:
        raise RuntimeError("changed export reached claim or writer")

    wrong_root = output / "wrong-status"
    wrong = FakeTransport(baseline)
    wrong.status_value = 83
    try:
        execute_one_fake(wrong_root, wrong, {})
    except RuntimeError as exc:
        if "status" not in str(exc):
            raise
    else:
        raise RuntimeError("stale GDNEXT was accepted")
    if wrong_root.exists() or wrong.written:
        raise RuntimeError("stale status reached claim or writer")

    class PostDrift(FakeTransport):
        def export_all(self) -> dict[str, bytes]:
            data = super().export_all()
            if self.status_value > 84:
                data["EzDcSave"] = bytes([data["EzDcSave"][0] ^ 1]) + data["EzDcSave"][1:]
            return data

    post_root = output / "post-drift"
    post_drift = PostDrift(baseline)
    try:
        execute_one_fake(post_root, post_drift, {})
    except RuntimeError as exc:
        if "export differs" not in str(exc):
            raise
    else:
        raise RuntimeError("postwriter export drift was accepted")
    if (plan(post_root, {})["status"] != "AMBIGUOUS" or
            not (post_root / "000-d-20/claim.json").exists() or
            (post_root / "000-d-20/complete.json").exists()):
        raise RuntimeError("postwriter drift did not retain ambiguous claim")

    class WrongTarget(FakeTransport):
        def writer(self, stage: dict, program: bytes, expected: bytes) -> int:
            result = super().writer(stage, program, expected)
            self.written[stage["id"]] = b"\0" * len(expected)
            return result

    wrong_target_root = output / "wrong-target"
    wrong_target = WrongTarget(baseline)
    try:
        execute_one_fake(wrong_target_root, wrong_target, {})
    except RuntimeError as exc:
        if "postwriter" not in str(exc):
            raise
    else:
        raise RuntimeError("wrong target bytes were accepted")
    if (plan(wrong_target_root, {})["status"] != "AMBIGUOUS" or
            (wrong_target_root / "000-d-20/complete.json").exists()):
        raise RuntimeError("wrong target did not retain ambiguous claim")

    class NotFake(FakeTransport):
        fake_only = False

    try:
        execute_one_fake(output / "physical-refused", NotFake(baseline), {})
    except RuntimeError as exc:
        if "physical dispatch" not in str(exc):
            raise
    else:
        raise RuntimeError("nonfake transport was accepted")

    result = {"GD19_boundary_sha256": GD19_BOUNDARY_SHA,
              "physical_dispatch_enabled": PHYSICAL_DISPATCH_ENABLED,
              "saved_physical_exports": len(baseline),
              "first_two_fake_stages": ["d:20", "d:21"],
              "separate_claims_and_review_pins": True,
              "hash_only_review_refused": True,
              "lost_stage_folder_independent_lock_refused": True,
              "altered_result_evidence_refused": True,
              "ambiguous_writer_replay_refused": True,
              "changed_export_refused_before_claim": True,
              "stale_status_refused_before_claim": True,
              "postwriter_export_drift_ambiguous": True,
              "wrong_target_bytes_ambiguous": True,
              "nonfake_transport_refused": True,
              "scope": "fake transport only; no COM4 or physical writer",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    main()
