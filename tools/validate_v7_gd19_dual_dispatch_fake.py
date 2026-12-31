"""Exercise the disabled GD19-bound dispatch design without opening USB."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT
from plan_v7_gd19_dual_dispatch import (DisposableFakeTransport, GD19_BOUNDARY_SHA,
                                        PHYSICAL_DISPATCH_ENABLED, execute_one_fake,
                                        independent_lock, physical_baselines, plan,
                                        read_bundle, remaining_stages, sha, stage_folder)


def main() -> dict:
    manifest = read_bundle()
    baseline = physical_baselines(manifest)
    output = Path(tempfile.mkdtemp(prefix="v7-gd19-dual-fake-", dir=ROOT / ".build"))
    normal = output / "normal"
    fake = DisposableFakeTransport(baseline)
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
        execute_one_fake(lost_root, DisposableFakeTransport(baseline), {})
    except RuntimeError as exc:
        if "AMBIGUOUS" not in str(exc):
            raise
    else:
        raise RuntimeError("lost stage folder enabled replay")

    altered_evidence = output / "altered-evidence"
    altered_fake = DisposableFakeTransport(baseline)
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
    failed = DisposableFakeTransport(baseline, fault="writer_timeout")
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
    drift = DisposableFakeTransport(changed)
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
    wrong = DisposableFakeTransport(baseline)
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

    post_root = output / "post-drift"
    post_drift = DisposableFakeTransport(baseline, fault="post_export_drift")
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

    wrong_target_root = output / "wrong-target"
    wrong_target = DisposableFakeTransport(baseline, fault="wrong_target")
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

    # Traverse every reviewed D data stage, then place a forged completed
    # folder and review pin at the first unreviewed header stage. The planner
    # must reject the stage kind before it examines that caller-controlled data.
    all_root = output / "to-unreviewed-header"
    all_fake = DisposableFakeTransport(baseline)
    all_reviewed: dict[str, dict] = {}
    remaining = remaining_stages(manifest)
    if len(remaining) != 65 or remaining[18]["id"] != "d:48":
        raise RuntimeError("first unreviewed stage layout changed")
    for stage in remaining[:18]:
        all_fake.status_value = stage["index"] + 64
        decision = plan(all_root, all_reviewed)
        if decision["status"] != "READY_FAKE_ONLY" or decision["stage"] != stage["id"]:
            raise RuntimeError(f"reviewed stage order changed at {stage['id']}")
        result = execute_one_fake(all_root, all_fake, all_reviewed)
        if result["status"] != "AWAIT_REVIEW":
            raise RuntimeError(f"{stage['id']} did not wait for review")
        all_reviewed[stage["id"]] = {
            "kind": "independent_fake_review_v1", "stage": stage["id"],
            "certificate_sha256": result["certificate_sha256"],
            "preflight_sha256": result["preflight_sha256"],
            "result_sha256": result["result_sha256"]}
    if (plan(all_root, all_reviewed)["status"] != "UNREVIEWED_GUARD" or
            plan(all_root, all_reviewed)["stage"] != "d:48"):
        raise RuntimeError("unreviewed D header did not stop the batch")
    forged = stage_folder(all_root, 18, remaining[18])
    forged.mkdir()
    (forged / "complete.json").write_text('{"stage":"d:48"}\n')
    independent_lock(all_root, 18, remaining[18]).write_text("forged lock\n")
    forged_review = dict(all_reviewed)
    forged_review["d:48"] = {"kind": "independent_fake_review_v1",
                             "stage": "d:48", "certificate_sha256": "0" * 64,
                             "preflight_sha256": "0" * 64,
                             "result_sha256": "0" * 64}
    if plan(all_root, forged_review)["status"] != "UNREVIEWED_STAGE_CLAIM":
        raise RuntimeError("forged unreviewed completion was traversed")

    class DuckTransport:
        fake_only = True

        def __init__(self, wrapped: DisposableFakeTransport):
            self.wrapped = wrapped

        def __getattr__(self, name: str):
            return getattr(self.wrapped, name)

    try:
        execute_one_fake(output / "physical-refused",
                         DuckTransport(DisposableFakeTransport(baseline)), {})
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
              "unreviewed_completed_header_refused": True,
              "nonfake_transport_refused": True,
              "scope": "fake transport only; no COM4 or physical writer",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    main()
