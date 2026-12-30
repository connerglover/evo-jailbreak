"""Run the complete v7 host install chain on disposable emulator flash.

This invokes the existing guarded stage installer, pauses after one checked
stage boundary, resumes from the saved flash, then transfers all five grouped
modules and requests the one deferred OS Reset RAM. It has no hardware mode.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT
from build_resident_v7 import digest, verify as verify_build


SOURCE = ROOT / ".build/resident-gc-final-gc-8sz93dfm/working.flash"
BUILD = ROOT / ".build/resident-v7-source-a"
REFERENCE_D_SHA256 = "7e0fc72cfce964684524c40406017b06107702ff2be5b4140105c14f0972fa0e"
STAGE = ROOT / "tools/validate_guest_resident_upgrade.py"
GUARDS = ROOT / "tools/validate_guest_resident_upgrade_guards.py"
CONTINUATION = ROOT / "tools/validate_resident_v7_one_reset.py"


def parse_report(stdout: str) -> dict:
    return json.loads(stdout[stdout.index("{"):])


def invoke(output: Path, label: str, script: Path, *args: str) -> dict:
    command = [sys.executable, str(script), *args]
    process = subprocess.run(command, cwd=ROOT, capture_output=True,
                             text=True, check=False)
    (output / f"{label}.stdout.txt").write_text(process.stdout, encoding="utf-8")
    (output / f"{label}.stderr.txt").write_text(process.stderr, encoding="utf-8")
    if process.returncode:
        raise RuntimeError(f"{label} failed: {process.stderr.strip()}")
    try:
        return parse_report(process.stdout)
    except ValueError as exc:
        raise RuntimeError(f"{label} did not emit a JSON result") from exc


def finalize(output: Path, source: bytes, old_header: int,
             pause_after: int, next_index: int, stage_count: int) -> dict:
    """Recheck saved subprocess evidence without repeating a guest write."""
    def saved(label: str) -> dict:
        return parse_report((output / f"{label}.stdout.txt").read_text(
            encoding="utf-8"))

    wrong = bytearray(source)
    wrong[16 + old_header + 4] = 0
    if ((output / "wrong-layout.flash").read_bytes() != bytes(wrong) or
            "source flash differs from stage package" not in
            (output / "wrong-layout.stderr.txt").read_text(encoding="utf-8")):
        raise RuntimeError("saved wrong-layout refusal differs")
    guards, paused, resumed, continued = (saved(label) for label in
                                          ("guest-guards", "paused", "resumed",
                                           "one-reset"))
    if (set(guards["cases"]) != {"occupied_target", "old_hook_changed",
                                    "data_out_of_order", "retire_before_data"} or
            any(case["guest_resets"] or case["flash_changes"]
                for case in guards["cases"].values())):
        raise RuntimeError("saved guest guard results differ")
    partial = Path(paused["output"]) / "working.flash"
    installed = Path(resumed["output"]) / "working.flash"
    if (paused.get("stopped_after") != pause_after or
            not paused.get("old_hook_active") or not partial.is_file() or
            not resumed.get("resumed_after_reset") or
            not resumed.get("guest_installed_record_matches_package") or
            not resumed.get("home_ok") or not resumed.get("apps_list_ok") or
            digest(installed.read_bytes()) != REFERENCE_D_SHA256):
        raise RuntimeError("saved stage pause/resume result differs")
    required = ("single_deferred_reset_requested",
                "damaged_EVSA_refused_without_reset_or_flash_write",
                "mismatched_state_refused_without_flash_write",
                "GCFIXC_matches_independent_reference",
                "prior_active_records_and_signed_images_preserved",
                "home_and_apps_list_passed")
    if (not all(continued.get(key) is True for key in required) or
            continued.get("resident_callback_marker") != "0x55" or
            continued.get("checkpoint_tag") != "0x02002e0f"):
        raise RuntimeError("saved one-reset continuation differs")
    for result, key in ((guards, "output"), (paused, "output"),
                        (resumed, "output"), (continued, "evidence_dir")):
        summary = Path(result[key]) / "summary.json"
        if (not summary.is_file() or
                json.loads(summary.read_text(encoding="utf-8")) != result):
            raise RuntimeError(f"subprocess summary differs: {summary}")
    result = {
        "source_active_records": 14,
        "stage_count": stage_count,
        "paused_after_stage": pause_after,
        "resumed_at_stage": next_index,
        "partial_flash_sha256": digest(partial.read_bytes()),
        "installed_GCFIXD_sha256": digest(installed.read_bytes()),
        "wrong_layout_host_preflight_refused": True,
        "four_guest_layout_controls_refused_without_writes": True,
        "one_deferred_OS_reset_completed_GCFIXC": True,
        "final_GCFIXC_checkpoint_tag": continued["checkpoint_tag"],
        "stage_evidence": [paused["output"], resumed["output"]],
        "guard_evidence": guards["output"],
        "continuation_evidence": continued["evidence_dir"],
        "scope": "one host command on disposable emulator; not autonomous calculator install",
        "evidence_dir": str(output),
    }
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                          encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-flash", type=Path, default=SOURCE)
    parser.add_argument("--build-dir", type=Path, default=BUILD)
    parser.add_argument("--pause-after", type=int, default=2,
                        help="checked data stage where the host run stops and resumes")
    parser.add_argument("--finalize-from", type=Path,
                        help="verify completed saved emulator evidence without guest writes")
    args = parser.parse_args()
    source_path, build = args.source_flash.resolve(), args.build_dir.resolve()
    verify_build(build)
    stage_dir = build / "candidate"
    manifest = json.loads((stage_dir / "manifest.json").read_text(encoding="utf-8"))
    source = source_path.read_bytes()
    chain = entries(source)
    old = [item for item in chain if item.name == "GCFIXB" and item.status == 255]
    indices = [stage["index"] for stage in manifest["stages"]]
    if (digest(source) != manifest["source_flash_sha256"] or
            len(chain) != 14 or any(item.status != 255 for item in chain) or
            len(old) != 1 or old[0].length != 4096 or
            args.pause_after not in indices[:-1] or
            args.pause_after < 0 or
            manifest.get("target_name") != "GCFIXD" or len(indices) != 41):
        raise RuntimeError("source is not the reviewed 14-record v7 stage layout")
    next_index = indices[indices.index(args.pause_after) + 1]
    if manifest["stages"][indices.index(next_index)]["label"] != "data":
        raise RuntimeError("pause boundary must precede a guarded data stage")
    if args.finalize_from is not None:
        output = args.finalize_from.resolve()
        if not output.is_relative_to((ROOT / ".build").resolve()):
            raise RuntimeError("saved evidence must be in this repository's .build")
        print(json.dumps(finalize(output, source, old[0].header,
                                  args.pause_after, next_index, len(indices)), indent=2))
        return
    output = Path(tempfile.mkdtemp(prefix="resident-v7-end-to-end-", dir=ROOT / ".build"))

    # Wrong-layout host preflight must reject before a writer is transferred.
    wrong = bytearray(source)
    wrong[16 + old[0].header + 4] = 0
    wrong_flash = output / "wrong-layout.flash"
    wrong_flash.write_bytes(wrong)
    refusal = subprocess.run(
        [sys.executable, str(STAGE), "--source-flash", str(wrong_flash),
         "--stage-dir", str(stage_dir), "--stop-after", "0"],
        cwd=ROOT, capture_output=True, text=True, check=False)
    (output / "wrong-layout.stderr.txt").write_text(refusal.stderr, encoding="utf-8")
    if (refusal.returncode == 0 or
            "source flash differs from stage package" not in refusal.stderr or
            wrong_flash.read_bytes() != bytes(wrong)):
        raise RuntimeError("wrong-layout host preflight did not refuse unchanged")
    print("wrong layout: host preflight refused", flush=True)

    guards = invoke(output, "guest-guards", GUARDS,
                    "--source-flash", str(source_path), "--stage-dir", str(stage_dir))
    if (set(guards["cases"]) != {"occupied_target", "old_hook_changed",
                                    "data_out_of_order", "retire_before_data"} or
            any(case["guest_resets"] or case["flash_changes"]
                for case in guards["cases"].values())):
        raise RuntimeError("v7 guest wrong-layout controls changed flash")
    print("four guest layout guards: refused without flash writes", flush=True)

    paused = invoke(output, "paused", STAGE, "--source-flash", str(source_path),
                    "--stage-dir", str(stage_dir), "--stop-after",
                    str(args.pause_after))
    partial = Path(paused["output"]) / "working.flash"
    if (paused.get("stopped_after") != args.pause_after or
            not paused.get("old_hook_active") or not partial.is_file()):
        raise RuntimeError("stage-boundary pause did not produce a resumable flash")
    print(f"paused after stage {args.pause_after}; old hook active", flush=True)

    resumed = invoke(output, "resumed", STAGE, "--source-flash", str(source_path),
                     "--stage-dir", str(stage_dir), "--resume-from", str(partial),
                     "--start-at-index", str(next_index))
    installed = Path(resumed["output"]) / "working.flash"
    if (not resumed.get("resumed_after_reset") or
            not resumed.get("guest_installed_record_matches_package") or
            not resumed.get("home_ok") or not resumed.get("apps_list_ok") or
            digest(installed.read_bytes()) != REFERENCE_D_SHA256):
        raise RuntimeError("resumed 41-stage install differs from v7 reference")
    print("GCFIXD stage install resumed and matched pinned reference", flush=True)

    continued = invoke(output, "one-reset", CONTINUATION,
                       "--source", str(installed), "--build-dir", str(build))
    required = ("single_deferred_reset_requested",
                "damaged_EVSA_refused_without_reset_or_flash_write",
                "mismatched_state_refused_without_flash_write",
                "GCFIXC_matches_independent_reference",
                "prior_active_records_and_signed_images_preserved",
                "home_and_apps_list_passed")
    if (not all(continued.get(key) is True for key in required) or
            continued.get("resident_callback_marker") != "0x55" or
            continued.get("checkpoint_tag") != "0x02002e0f"):
        raise RuntimeError("one-reset continuation did not complete v7")
    result = finalize(output, source, old[0].header,
                      args.pause_after, next_index, len(indices))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
