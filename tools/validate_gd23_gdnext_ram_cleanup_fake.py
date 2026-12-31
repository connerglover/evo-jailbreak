"""Disposable fake USB and guest-flash controls for GD23 RAM-only cleanup."""

from __future__ import annotations

from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
from unittest.mock import patch

from audit_launcher_registry import ROOT
import cleanup_gd23_ambiguous_gdnext_ram as cleanup
import reconcile_gd23_ambiguous_candidate as original


class FakeUsb:
    def __init__(self, *, fault: str | None = None):
        self.fault = fault
        self.calls: list[tuple[str, ...]] = []
        self.deleted = False
        self.info = (cleanup.PASSIVE / "device-info.txt").read_text(encoding="utf-8")
        self.before = (cleanup.PASSIVE / "directory.txt").read_text(encoding="utf-8")
        self.after = "\n".join(line for line in self.before.splitlines()
                               if not line.strip().startswith("GDNEXT ")) + "\n"

    def call(self, *args: str) -> str:
        self.calls.append(args)
        if args == ("--get-info",):
            if self.fault == "wrong-identity" and not self.deleted:
                return self.info.replace("id: 3510710", "id: 3510711")
            if self.fault == "wrong-after-identity" and self.deleted:
                return self.info.replace("id: 3510710", "id: 3510711")
            return self.info
        if args == ("--list-files",):
            if self.fault == "wrong-before" and not self.deleted:
                return self.before.replace("size=    5560", "size=    5559")
            if self.fault == "wrong-after" and self.deleted:
                return self.before
            return self.after if self.deleted else self.before
        if args == ("--delete-file", "GDNEXT", "15"):
            self.deleted = True
            if self.fault == "delete-timeout":
                raise TimeoutError("ambiguous fake USB delete")
            return "deleted GDNEXT from RAM\n"
        raise RuntimeError(f"unexpected fake USB command {args}")


def main() -> dict:
    if not cleanup.PHYSICAL_CLEANUP_ENABLED or cleanup.OUTPUT.exists() or cleanup.INTENT.exists():
        raise RuntimeError("reviewed GD23 cleanup is not armed and unclaimed")
    prior = cleanup.saved_state()
    if len(prior) != 23:
        raise RuntimeError("saved full directory differs")
    originals = {
        "claim": original.PHYSICAL_STAGE / "claim.json",
        "marker": original.PHYSICAL_STAGE / "evidence/stage-marker.json",
        "lock": original.PHYSICAL_LOCK,
        "events": original.PHYSICAL_STAGE / "evidence/events.jsonl",
    }
    original_hashes = {key: cleanup.digest(path) for key, path in originals.items()}
    fixed_before = cleanup.OUTPUT.exists(), cleanup.INTENT.exists()
    base = Path(tempfile.mkdtemp(prefix="gd23-gdnext-cleanup-fake-", dir=ROOT / ".build"))
    guest = base / "guest.flash"
    guest.write_bytes(original.GUEST_SOURCE.read_bytes())
    guest_sha = cleanup.digest(guest)

    def attempt(name: str, fault: str | None = None):
        fake = FakeUsb(fault=fault)
        output, intent = base / name, base / f"{name}-intent.json"
        return fake, output, intent, lambda *_: fake

    fake, output, intent, factory = attempt("success")
    receipt = cleanup.enter_once(port="GUEST-NO-PORT", arm_token="fake",
                                 output=output, intent=intent,
                                 transport_factory=factory, testing_guest=True)
    if (receipt["removed"] != "GDNEXT type=15 RAM" or
            receipt["physical_run"] or
            fake.calls != [("--get-info",), ("--list-files",),
                           ("--delete-file", "GDNEXT", "15"),
                           ("--get-info",), ("--list-files",)] or
            not (output / "boundary.json").is_file() or not intent.is_file() or
            cleanup.digest(guest) != guest_sha):
        raise RuntimeError("fake success changed guest flash or skipped exact cleanup")
    try:
        cleanup.enter_once(port="GUEST-NO-PORT", arm_token="fake", output=output,
                           intent=intent, transport_factory=factory, testing_guest=True)
    except RuntimeError as exc:
        if "never replay" not in str(exc):
            raise
    else:
        raise RuntimeError("successful cleanup replayed")
    lost_output_intent = base / "lost-output-intent.json"
    cleanup.recovery.create_once(lost_output_intent, {"kind": "disposable_one_use_test"})
    lost_fake = FakeUsb()
    try:
        cleanup.enter_once(port="GUEST-NO-PORT", arm_token="fake",
                           output=base / "lost-output", intent=lost_output_intent,
                           transport_factory=lambda *_: lost_fake, testing_guest=True)
    except RuntimeError as exc:
        if "never replay" not in str(exc) or lost_fake.calls:
            raise
    else:
        raise RuntimeError("deleted output bypassed independent intent")

    for fault in ("wrong-identity", "wrong-before", "delete-timeout",
                  "wrong-after", "wrong-after-identity"):
        fake, target, marker, factory = attempt(fault, fault)
        try:
            cleanup.enter_once(port="GUEST-NO-PORT", arm_token="fake",
                               output=target, intent=marker,
                               transport_factory=factory, testing_guest=True)
        except (RuntimeError, TimeoutError):
            pass
        else:
            raise RuntimeError(f"{fault} reached completed receipt")
        preflight = fault in ("wrong-identity", "wrong-before")
        if ((("--delete-file", "GDNEXT", "15") in fake.calls) == preflight or
                marker.exists() == preflight or target.exists() == preflight or
                (target / "boundary.json").exists()):
            raise RuntimeError(f"{fault} crossed wrong one-use boundary")
        if not preflight:
            if not (target / "failure.txt").is_file():
                raise RuntimeError(f"{fault} lost ambiguity evidence")
            try:
                cleanup.enter_once(port="GUEST-NO-PORT", arm_token="fake",
                                   output=target, intent=marker,
                                   transport_factory=factory, testing_guest=True)
            except RuntimeError as exc:
                if "never replay" not in str(exc):
                    raise
            else:
                raise RuntimeError(f"{fault} replayed after attempted delete")
    for key in ("directory.txt", "current-screen.png"):
        with patch.dict(cleanup.PASSIVE_HASHES, {key: "0" * 64}):
            try:
                cleanup.saved_state()
            except RuntimeError as exc:
                if "differs" not in str(exc):
                    raise
            else:
                raise RuntimeError(f"changed passive {key} was accepted")
    with patch.dict(cleanup.SOURCE_PINS, {"claim": "0" * 64}):
        try:
            cleanup.source_pins_unchanged()
        except RuntimeError as exc:
            if "changed" not in str(exc):
                raise
        else:
            raise RuntimeError("changed original claim pin was accepted")
    status_output = io.StringIO()
    with redirect_stdout(status_output):
        cleanup.main([])
    status = json.loads(status_output.getvalue())
    if (not status.get("physical_cleanup_enabled") or
            status.get("physical_output_exists") or status.get("physical_intent_exists")):
        raise RuntimeError("armed no-port status differs")
    for port, token in (("COM4", "WRONG-TOKEN"),
                        ("WRONG-PORT", cleanup.ARM_TOKEN)):
        refused = subprocess.run(["python", str(ROOT / "tools/cleanup_gd23_ambiguous_gdnext_ram.py"),
                                  "--port", port, "--arm-token", token],
                                 cwd=ROOT, text=True, capture_output=True)
        if refused.returncode == 0 or "exact reviewed port and token required" not in refused.stderr:
            raise RuntimeError("wrong-token or wrong-port cleanup CLI was accepted")
    if ((cleanup.OUTPUT.exists(), cleanup.INTENT.exists()) != fixed_before or
            {key: cleanup.digest(path) for key, path in originals.items()} != original_hashes or
            cleanup.digest(guest) != guest_sha):
        raise RuntimeError("fake checks changed physical evidence or guest flash")
    result = {"scope": "GD23 RAM cleanup fake USB; no COM4",
              "saved_screen": "GDNEXT88", "saved_directory_rows": len(prior),
              "exact_delete": ["--delete-file", "GDNEXT", "15"],
              "before_after_directory": "exact prior minus GDNEXT RAM row",
              "preflight_refusals": ["wrong-identity", "wrong-before"],
              "durable_intent_retained": ["delete-timeout", "wrong-after",
                                          "wrong-after-identity", "lost-output"],
              "replay_refused": True, "passive_and_original_pin_refusals": True,
              "guest_flash_unchanged": True,
              "armed_no_port_wrong_token_wrong_port_refused": True,
              "fixed_physical_output_and_intent_absent": True,
              "evidence_dir": str(base)}
    (base / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
