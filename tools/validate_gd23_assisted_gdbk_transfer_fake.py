"""Disposable one-use controls for disabled GD23 RAM cleanup and transfer."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import tempfile

from audit_launcher_registry import ROOT
from plan_v7_gd19_dual_dispatch import physical_baselines, read_bundle, sha
import run_gd23_assisted_gdbk_transfer_candidate as candidate


class FakeTransport:
    def __init__(self, port: str, output: Path, *, fault: str | None = None):
        if port != "GUEST-NO-PORT":
            raise RuntimeError("fake transport received physical port")
        self.output = output
        self.fault = fault
        self.state = "old"
        self.calls = []
        self.baseline = physical_baselines(read_bundle())
        cleanup = candidate.original.PHYSICAL_LOCK.parent / "gd23-gdnext-ram-cleanup-2026-12-30-a"
        self.info = (cleanup / "after-info.txt").read_text(encoding="utf-8")
        self.before = (cleanup / "before-directory.txt").read_text(encoding="utf-8")
        self.clean = (cleanup / "after-directory.txt").read_text(encoding="utf-8")
        self.new = self.clean + "  GDBK23              type=15  size=    4403  RAM\n"

    def call(self, *args: str) -> str:
        self.calls.append(args)
        if args == ("--get-info",):
            return self.info.replace("id: 3510710", "id: 9999999") if self.fault == "identity" else self.info
        if args == ("--list-files",):
            value = {"old": self.before, "clean": self.clean, "new": self.new}[self.state]
            if self.fault == "directory" and self.state == "old":
                return value.replace("GDNEXT", "BADNAME")
            if self.fault == "after-directory" and self.state == "new":
                return value.replace("GDBK23", "BADNAME")
            return value
        if args and args[0] == "--get-file":
            _, name, _kind, path = args
            raw = self.baseline[name]
            if self.fault == "export" and self.state == "new" and name == "APPIMG":
                raw = bytes([raw[0] ^ 1]) + raw[1:]
            Path(path).write_bytes(raw)
            return "exported"
        if args == ("--delete-file", "GDNEXT", "15"):
            if self.state != "old":
                raise RuntimeError("duplicate or out-of-order GDNEXT cleanup")
            self.state = "clean"
            if self.fault == "delete-timeout":
                raise TimeoutError("ambiguous exact-name RAM cleanup")
            return "deleted"
        if args == (str(candidate.PROGRAM), "GDBK23"):
            if self.state != "clean":
                raise RuntimeError("GDBK23 transfer before GDNEXT cleanup")
            self.state = "new"
            if self.fault == "transfer-timeout":
                raise TimeoutError("ambiguous RAM-only transfer")
            return "transferred"
        raise RuntimeError(f"forbidden fake USB command {args}")


def main() -> dict:
    if not candidate.PHYSICAL_TRANSFER_ENABLED:
        raise RuntimeError("reviewed GD23 assisted transfer is not armed")
    candidate.verify_arm_manifest()
    fixed_before = (candidate.OUTPUT.exists(), candidate.LOCK.exists())
    original_paths = (candidate.assisted.FAILED / "claim.json",
                      candidate.assisted.FAILED / "evidence/events.jsonl",
                      candidate.original.PHYSICAL_STAGE / "claim.json")
    original_hashes = tuple(sha(p.read_bytes()) for p in original_paths)
    root = Path(tempfile.mkdtemp(prefix="gd23-assisted-transfer-fake-", dir=ROOT / ".build"))

    def attempt(label: str, fault: str | None = None):
        output = root / label
        lock = root / f"{label}-one-use-lock.json"
        used = []

        def factory(port: str, evidence: Path):
            transport = FakeTransport(port, evidence, fault=fault)
            used.append(transport)
            return transport

        result = candidate.enter_once(port="GUEST-NO-PORT", arm_token="GUEST-ONLY",
                                      output=output, lock=lock,
                                      transport_factory=factory, testing_guest=True)
        return result, output, lock, used

    good, output, lock, used = attempt("success")
    if (good["state"] != "AWAITING_OWNER_Y_EQUALS" or good["physical_run"] or
            good["writer_or_probe_run_used"] or good["archive_exports_before_after"] != 13 or
            not output.joinpath("claim.json").is_file() or
            not output.joinpath("receipt.json").is_file() or not lock.is_file() or
            used[0].state != "new" or
            [row[0] for row in used[0].calls].count("--get-file") != 26 or
            [row[0] for row in used[0].calls].count("--delete-file") != 1 or
            [row[0] for row in used[0].calls].count(str(candidate.PROGRAM)) != 1 or
            any(row[0] in ("--screenshot", "--key", "--keys") for row in used[0].calls)):
        raise RuntimeError("fake transfer did not stop before owner run")
    try:
        attempt("success")
    except RuntimeError as exc:
        if "no replay" not in str(exc):
            raise
    else:
        raise RuntimeError("successful transfer replayed")
    for label, fault in (("wrong-identity", "identity"),
                         ("wrong-directory", "directory"),
                         ("delete-timeout", "delete-timeout"),
                         ("transfer-timeout", "transfer-timeout"),
                         ("changed-export", "export"),
                         ("changed-after-directory", "after-directory")):
        target, one_lock = root / label, root / f"{label}-one-use-lock.json"
        try:
            attempt(label, fault)
        except (RuntimeError, TimeoutError):
            pass
        else:
            raise RuntimeError(f"{label} reached receipt")
        if not one_lock.is_file() or target.joinpath("receipt.json").exists():
            raise RuntimeError(f"{label} lost one-use lock or wrote receipt")
        if fault in ("delete-timeout", "transfer-timeout", "export", "after-directory") \
                and not target.joinpath("claim.json").is_file():
            raise RuntimeError(f"{label} lost mutation claim")
        try:
            attempt(label)
        except RuntimeError as exc:
            if "no replay" not in str(exc):
                raise
        else:
            raise RuntimeError(f"{label} replayed")
    for port, token in (("WRONG-PORT", candidate.ARM_TOKEN),
                        ("COM4", "WRONG-TOKEN")):
        refused = subprocess.run(("python", str(ROOT / "tools/run_gd23_assisted_gdbk_transfer_candidate.py"),
                                  "--port", port, "--arm-token", token),
                                 cwd=ROOT, capture_output=True, text=True)
        if refused.returncode == 0 or "exact reviewed COM4 port" not in refused.stderr:
            raise RuntimeError("armed assisted transfer accepted wrong port or token")
    status = subprocess.run(("python", str(ROOT / "tools/run_gd23_assisted_gdbk_transfer_candidate.py")),
                            cwd=ROOT, capture_output=True, text=True, check=True)
    if not json.loads(status.stdout)["physical_transfer_enabled"]:
        raise RuntimeError("armed no-port status did not report enabled gate")
    if ((candidate.OUTPUT.exists(), candidate.LOCK.exists()) != fixed_before or
            tuple(sha(p.read_bytes()) for p in original_paths) != original_hashes):
        raise RuntimeError("fake transfer changed physical evidence")
    summary = {"physical_transfer_enabled": True,
               "state": "AWAITING_OWNER_Y_EQUALS",
               "arm_manifest_sha256": sha(candidate.ARM_MANIFEST.read_bytes()),
               "normalized_source_sha256": candidate.normalized_source_sha256(),
               "program_sha256": candidate.PROGRAM_SHA256,
               "one_exact_GDNEXT_RAM_delete": True,
               "one_GDBK23_RAM_transfer": True,
               "thirteen_exports_before_after": True,
               "no_screenshot_keys_or_writer": True,
               "wrong_identity_directory_export_timeout_claims_refused": True,
               "one_use_replay_refused": True,
               "physical_paths_unchanged": True,
               "wrong_port_token_refused": True,
               "armed_no_port_status_passed": True,
               "scope": "disposable fake transport; no COM4",
               "evidence_dir": str(root)}
    (root / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                       encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    main()
