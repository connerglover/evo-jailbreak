"""Disposable supplied-file checks for the GD23 user-assisted readback path."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from audit_launcher_registry import ROOT
from plan_v7_gd19_dual_dispatch import physical_baselines, read_bundle, sha
import verify_gd23_assisted_readback as assisted


GUEST_SCREENS = ROOT / ".build/gd23-postreadback-guest-ztyqc3kl/success/evidence"
PHYSICAL_PREWRITE = assisted.original.PHYSICAL_STAGE / "evidence"
CLEANUP = assisted.prior.cleanup.OUTPUT


def refused(label: str, action) -> None:
    try:
        action()
    except (RuntimeError, ValueError):
        return
    raise RuntimeError(f"{label} was accepted")


def main() -> dict:
    original_paths = (assisted.FAILED / "claim.json",
                      assisted.FAILED / "evidence/events.jsonl",
                      assisted.prior.PHYSICAL_LOCK,
                      assisted.original.PHYSICAL_STAGE / "claim.json")
    original_hashes = tuple(sha(path.read_bytes()) for path in original_paths)
    fixed_before = (assisted.prior.PHYSICAL_OUTPUT.exists(),
                    assisted.original.PHYSICAL_STAGE.joinpath("boundary.json").exists())
    root = Path(tempfile.mkdtemp(prefix="gd23-assisted-guest-", dir=ROOT / ".build"))
    evidence = root / "evidence"
    evidence.mkdir()
    before = (CLEANUP / "before-directory.txt")
    after = (CLEANUP / "after-directory.txt")
    if assisted.directory_action(before)["state"] != "NEEDS_EXACT_GDNEXT_RAM_CLEANUP":
        raise RuntimeError("guest current-directory cleanup branch differs")
    if assisted.verify_exact_cleanup(before, after)["state"] != \
            "EXACT_GDNEXT_RAM_CLEANUP_VERIFIED":
        raise RuntimeError("guest exact-name cleanup proof differs")
    for label in ("before", "after"):
        shutil.copyfile(after, evidence / f"directory-{label}.txt")
        shutil.copyfile(CLEANUP / "after-info.txt", evidence / f"device-info-{label}.txt")
        exports = evidence / f"exports-{label}"
        exports.mkdir()
        for name, raw in physical_baselines(read_bundle()).items():
            (exports / f"{name}.bin").write_bytes(raw)
    shutil.copyfile(next(GUEST_SCREENS.glob("*gdnext*result.png")), evidence / "status.png")
    shutil.copyfile(next(GUEST_SCREENS.glob("*gdbk23*result.png")), evidence / "block.png")
    good = assisted.verify_supplied_evidence(evidence)
    if (good["GDNEXT"] != 88 or good["GDBK23"] != 44 or
            good["archive_exports"] != 13 or
            good["physical_completion"] != "REQUIRES_CAPTURE_CHRONOLOGY_REVIEW"):
        raise RuntimeError("assisted guest evidence was treated as physical completion")
    shutil.copyfile(next(PHYSICAL_PREWRITE.glob("*gdnext*result.png")), evidence / "status.png")
    refused("prewrite status 87", lambda: assisted.verify_supplied_evidence(evidence))
    shutil.copyfile(next(GUEST_SCREENS.glob("*gdnext*result.png")), evidence / "status.png")
    shutil.copyfile(next(PHYSICAL_PREWRITE.glob("*gdbk23*result.png")), evidence / "block.png")
    refused("prewrite block 42", lambda: assisted.verify_supplied_evidence(evidence))
    shutil.copyfile(next(GUEST_SCREENS.glob("*gdbk23*result.png")), evidence / "block.png")
    appimg = evidence / "exports-after/APPIMG.bin"
    raw = appimg.read_bytes()
    appimg.write_bytes(bytes([raw[0] ^ 1]) + raw[1:])
    refused("changed user export", lambda: assisted.verify_supplied_evidence(evidence))
    appimg.write_bytes(raw)
    shutil.copyfile(before, evidence / "directory-before.txt")
    refused("leftover GDNEXT RAM", lambda: assisted.verify_supplied_evidence(evidence))
    shutil.copyfile(after, evidence / "directory-before.txt")
    refused("wrong cleanup before", lambda: assisted.verify_exact_cleanup(after, before))
    refused("wrong cleanup after", lambda: assisted.verify_exact_cleanup(before, before))
    no_port = subprocess.run(("python", str(ROOT / "tools/verify_gd23_assisted_readback.py"),
                              "--port", "COM4"), cwd=ROOT, capture_output=True, text=True)
    if no_port.returncode == 0 or "unrecognized arguments" not in no_port.stderr:
        raise RuntimeError("assisted verifier accepted a USB port")
    if (tuple(sha(path.read_bytes()) for path in original_paths) != original_hashes or
            (assisted.prior.PHYSICAL_OUTPUT.exists(),
             assisted.original.PHYSICAL_STAGE.joinpath("boundary.json").exists()) != fixed_before):
        raise RuntimeError("assisted guest checks changed physical evidence")
    result = {"state": "USER_ASSISTED_EVIDENCE_MATCHES",
              "physical_completion": "REQUIRES_CAPTURE_CHRONOLOGY_REVIEW",
              "guest_GDNEXT": 88, "guest_GDBK23": 44,
              "exact_GDNEXT_RAM_cleanup_delta": True,
              "thirteen_exports_before_after": True,
              "wrong_status_block_export_leftover_ram_cleanup_refused": True,
              "COM4_argument_refused": True,
              "original_claim_lock_and_fixed_paths_unchanged": True,
              "scope": "copied guest screenshots and saved export fixtures; no USB",
              "evidence_dir": str(root)}
    (root / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                       encoding="utf-8")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    main()
