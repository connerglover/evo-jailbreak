"""Disposable refusal controls for disabled post-GDBK23 RAM cleanup."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT
from plan_v7_gd19_dual_dispatch import physical_baselines, read_bundle, sha
import cleanup_gd23_gdbk23_ram_candidate as cleanup


PHOTO = (ROOT / ".build/gd23-reconcile-entry-guest-iah47_zm/success/evidence/"
         "v7-after-gd12-gdbk23-db212430d1cb4cfc99390dc0f04564bf-result.png")


class FakeUsb:
    def __init__(self, *, fault: str | None = None):
        self.fault = fault
        self.calls = []
        self.deleted = False
        self.info = (cleanup.saved.PASSIVE / "device-info.txt").read_text()
        self.before = (cleanup.saved.PASSIVE / "directory.txt").read_text()
        self.after = "\n".join(line for line in self.before.splitlines()
                               if not line.strip().startswith("GDBK23 ")) + "\n"
        self.baseline = physical_baselines(read_bundle())

    def call(self, *args: str) -> str:
        self.calls.append(args)
        if args == ("--get-info",):
            return self.info.replace("id: 3510710", "id: 3510711") \
                if self.fault == "after-identity" and self.deleted else self.info
        if args == ("--list-files",):
            value = self.after if self.deleted else self.before
            if self.fault == "before-directory" and not self.deleted:
                return value.replace("size=    4404", "size=    4403")
            if self.fault == "after-directory" and self.deleted:
                return self.before
            return value
        if args and args[0] == "--get-file":
            _, name, _kind, path = args
            raw = self.baseline[name]
            if self.fault == "after-export" and self.deleted and name == "Image1":
                raw = bytes([raw[0] ^ 1]) + raw[1:]
            Path(path).write_bytes(raw)
            return "exported"
        if args == ("--delete-file", "GDBK23", "15"):
            self.deleted = True
            if self.fault == "timeout":
                raise TimeoutError("ambiguous fake deletion")
            return "deleted"
        raise RuntimeError(f"forbidden fake command {args}")


def main() -> dict:
    if cleanup.PHYSICAL_CLEANUP_ENABLED or cleanup.OUTPUT.exists() or cleanup.LOCK.exists():
        raise RuntimeError("physical cleanup gate or fixed paths differ")
    photo_sha = sha(PHOTO.read_bytes())
    base = Path(tempfile.mkdtemp(prefix="gd23-gdbk23-cleanup-fake-", dir=ROOT / ".build"))
    original_claim_sha = sha((cleanup.transfer.OUTPUT / "claim.json").read_bytes())
    original_lock_sha = sha(cleanup.transfer.LOCK.read_bytes())

    def attempt(label: str, fault: str | None = None, photo: Path = PHOTO):
        fake = FakeUsb(fault=fault)
        output = base / label
        lock = base / f"{label}-lock.json"
        def factory(port, _output):
            if port != "GUEST-NO-PORT":
                raise RuntimeError("fake received physical port")
            return fake
        result = cleanup.enter_once(port="GUEST-NO-PORT", token="GUEST-ONLY",
                                    output=output, lock=lock, photo=photo,
                                    photo_sha256=photo_sha,
                                    transport_factory=factory, testing_guest=True)
        return result, fake, output, lock

    good, fake, output, lock = attempt("success")
    if (good["owner_GDBLOCK"] != 44 or good["archive_exports_before_after"] != 13 or
            good["physical_run"] or not fake.deleted or
            fake.calls.count(("--delete-file", "GDBK23", "15")) != 1 or
            not output.joinpath("receipt.json").is_file() or not lock.is_file()):
        raise RuntimeError("fake cleanup positive case differs")
    try:
        attempt("success")
    except RuntimeError as exc:
        if "never replay" not in str(exc):
            raise
    else:
        raise RuntimeError("cleanup replay accepted")
    for label, fault in (("wrong-before", "before-directory"),
                         ("ambiguous-delete", "timeout"),
                         ("wrong-after", "after-directory"),
                         ("after-identity", "after-identity"),
                         ("after-export", "after-export")):
        output, lock = base / label, base / f"{label}-lock.json"
        try:
            attempt(label, fault)
        except (RuntimeError, TimeoutError):
            pass
        else:
            raise RuntimeError(f"{label} reached receipt")
        if output.joinpath("receipt.json").exists():
            raise RuntimeError(f"{label} wrote completion receipt")
        if fault != "before-directory" and (not lock.is_file() or
                                             not output.joinpath("failure.txt").is_file()):
            raise RuntimeError(f"{label} lost one-use ambiguity evidence")
        if fault == "before-directory" and (lock.exists() or output.exists()):
            raise RuntimeError("preflight error created cleanup claim")
    wrong_photo = base / "wrong-photo.png"
    wrong_photo.write_bytes(b"not a calculator screenshot")
    try:
        attempt("wrong-photo", photo=wrong_photo)
    except RuntimeError:
        pass
    else:
        raise RuntimeError("changed owner photo accepted")
    if ((base / "wrong-photo-lock.json").exists() or cleanup.OUTPUT.exists() or
            cleanup.LOCK.exists() or
            sha((cleanup.transfer.OUTPUT / "claim.json").read_bytes()) != original_claim_sha or
            sha(cleanup.transfer.LOCK.read_bytes()) != original_lock_sha):
        raise RuntimeError("fake cleanup touched physical evidence")
    result = {"scope": "disposable fake transport; no COM4",
              "physical_cleanup_enabled": False, "GDBLOCK": 44,
              "13_exports_before_after": True, "exact_RAM_delete": True,
              "replay_refused": True,
              "refusals": ["wrong photo", "wrong before directory", "ambiguous delete",
                           "wrong after directory", "wrong after identity", "changed export"],
              "spent_transfer_evidence_unchanged": True,
              "evidence_dir": str(base)}
    (base / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    main()
