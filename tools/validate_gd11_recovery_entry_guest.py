"""Run the GD11 recovery entry and PhysicalBackend on disposable guest flash.

This test temporarily arms the in-process entry gate and redirects its fixed
paths to a new test directory. It never opens a serial port or alters the
disabled physical entry on disk. The guest bridge models device info, the
13-file backup gate, and RAM deletion; transfer, keys, screens, and flash
execution use the emulator.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile
from unittest.mock import patch

from audit_launcher_registry import ROOT
from validate_resident_v7_desktop_guest import GuestDesktop, PERSISTENT, SIGNED
from validate_gd11_recovery_writer import SOURCE, SOURCE_SHA256
import run_gd11_recovery_candidate as offline
import run_gd11_recovery_physical_candidate as recovery
import run_gd11_recovery_usb_entry as entry
import run_resident_v7_usb as v7


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


class GuestPhysicalBackend(recovery.PhysicalBackend, GuestDesktop):
    """Keep the physical adapter logic, replacing only physical USB I/O."""

    def __init__(self, port: str, evidence_dir: Path, source: Path):
        if port != "GUEST-NO-PORT":
            raise RuntimeError("guest backend refuses a physical port")
        GuestDesktop.__init__(self, evidence_dir, source)

    def call(self, *args: str) -> str:
        return GuestDesktop.call(self, *args)

    def info(self) -> str:
        # The guest has no physical serial-info response. Use the immutable
        # reviewed hardware info capture, still checked by PhysicalBackend.
        return (offline.BACKUP / "before-info.txt").read_text(encoding="utf-8")

    def screenshot(self, path: Path):
        # DesktopUsb retains the selected-screen reference and fresh-file checks.
        return v7.DesktopUsb.screenshot(self, path)


def forbidden_serial(*_args, **_kwargs):
    raise RuntimeError("guest validation attempted physical serial access")


def main() -> dict:
    if digest(SOURCE.read_bytes()) != SOURCE_SHA256:
        raise RuntimeError("post-GD10 guest flash differs")
    pins_before = offline.verify_static()
    fixed = (recovery.CLAIM, recovery.CERTIFICATE,
             recovery.RECOVERY_OUTPUT / recovery.EVIDENCE_MARKER_NAME)
    fixed_before = [(path.exists(), digest(path.read_bytes()) if path.is_file() else None)
                    for path in fixed]
    entry.verify_gate()
    metadata = v7.package()
    stage = metadata["by_index"][11]
    target = 16 + int(stage["target_vma"], 16)
    wanted = (v7.PACKAGE / "GCFIXD.data.bin").read_bytes()[11 * 256:12 * 256]
    source = SOURCE.read_bytes()
    if (len(wanted) != 256 or digest(wanted) != stage["content_sha256"] or
            source[target:target + 256] != bytes([255]) * 256 or
            digest(offline.PINNED["GDR11v2"][0].read_bytes()) !=
            offline.PINNED["GDR11v2"][1]):
        raise RuntimeError("GD11 recovery source, target, or writer pin differs")

    output = Path(tempfile.mkdtemp(prefix="gd11-entry-guest-", dir=ROOT / ".build"))
    evidence = output / "evidence"
    claim = output / "claim.json"
    certificate = output / "certificate.json"
    source_copy = output / "source.flash"
    source_copy.write_bytes(source)
    used: list[GuestPhysicalBackend] = []

    def factory(port: str, directory: Path) -> GuestPhysicalBackend:
        backend = GuestPhysicalBackend(port, directory, source_copy)
        used.append(backend)
        return backend

    def runner(backend: GuestPhysicalBackend, directory: Path) -> dict:
        return recovery.run_fake_or_reviewed_backend(
            backend, claim=claim, certificate=certificate, evidence_dir=directory)

    # This is an isolated in-process test of the disabled path, not a physical
    # arm. The original fixed evidence paths and source files remain untouched.
    with (patch.object(recovery, "CLAIM", claim),
          patch.object(recovery, "CERTIFICATE", certificate),
          patch.object(recovery, "RECOVERY_OUTPUT", evidence),
          patch.object(recovery, "PHYSICAL_WRITER_ENABLED", True),
          patch.object(entry, "ENTRY_PHYSICAL_ENABLED", True),
          patch.object(recovery, "serial_python", forbidden_serial),
          patch.object(recovery, "ensure_client", forbidden_serial)):
        result = entry._enter_once(
            port="GUEST-NO-PORT", arm_token=entry.ARM_TOKEN,
            evidence_dir=evidence, backend_factory=factory, runner=runner)
        if len(used) != 1:
            raise RuntimeError("entry did not construct one physical adapter")
        backend = used[0]
        if not isinstance(backend, recovery.PhysicalBackend):
            raise RuntimeError("guest test skipped PhysicalBackend")
        try:
            entry._enter_once(port="GUEST-NO-PORT", arm_token=entry.ARM_TOKEN,
                              evidence_dir=evidence, backend_factory=factory,
                              runner=runner)
        except RuntimeError as exc:
            if "one-use claim or boundary already exists" not in str(exc):
                raise RuntimeError("one-use refusal had a different cause") from exc
            replay_refused = True
        else:
            raise RuntimeError("GD11 entry accepted a second run")

    after = backend.flash.read_bytes()
    claim_body = json.loads(claim.read_text(encoding="utf-8"))
    if (after[target:target + 256] != wanted or
            after[PERSISTENT.start:target] != source[PERSISTENT.start:target] or
            after[target + 256:PERSISTENT.stop] !=
            source[target + 256:PERSISTENT.stop] or
            after[SIGNED] != source[SIGNED] or
            backend.ram_python_names() or
            result.get("GDNEXT") != 76 or
            result.get("archive_exports") != 13 or
            result.get("writer_sha256") != offline.PINNED["GDR11v2"][1] or
            [x.get("value") for x in claim_body.get("probes", [])] != [75, 42] or
            result.get("writer_result", {}).get("value") != 42):
        raise RuntimeError("guest GD11 recovery postflight or flash delta differs")
    if offline.verify_static() != pins_before:
        raise RuntimeError("original ambiguous GD11 evidence changed")
    fixed_after = [(path.exists(), digest(path.read_bytes()) if path.is_file() else None)
                   for path in fixed]
    if fixed_after != fixed_before:
        raise RuntimeError("fixed physical recovery claim or boundary changed")
    expected_operations = ["--list-files", "--keys", "--key", "--screenshot",
                           "--delete-file"]
    if not all(operation in backend.operations for operation in expected_operations):
        raise RuntimeError("guest did not exercise the DesktopUsb transfer/run/cleanup path")
    summary = {
        "scope": "disposable emulator guest; no physical USB",
        "adapter": "PhysicalBackend with GuestDesktop transport methods",
        "entry": "_enter_once with in-process test path and flag overrides",
        "preflight": {"GDNEXT": 75, "GDBK11": 42, "exports": 13},
        "writer": "GDR11v2 NATIVE 42",
        "postflight": {"GDNEXT": 76, "exports": 13},
        "one_use_refused": replay_refused,
        "signed_image_unchanged": True,
        "persistent_delta": "exactly GD11 256-byte block",
        "original_ambiguous_evidence_unchanged": True,
        "fixed_physical_recovery_paths_unchanged": True,
        "guest_limits": ["device info and 13-file backup gate use pinned guest fixture",
                         "RAM Python deletion is modeled by guest bridge",
                         "physical serial timing, disconnects, and screenshot timeout are not exercised"],
        "evidence_dir": str(evidence),
    }
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                            encoding="utf-8")
    return summary


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
