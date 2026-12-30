"""Disposable guest GDNEXT pairs for GD11 recovery; no physical transport."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT
from resident_status_ocr import decode
from validate_resident_v7_desktop_guest import GuestDesktop, PERSISTENT, SIGNED
import run_resident_v7_usb as v7


SOURCE = ROOT / ".build/v7-GD10-desktop-guest-iauz8g8s/working.flash"
SOURCE_SHA256 = "6bdabcffd3daa13e096b4e7e71364c3b38e779d15c88ce866f223f69be4b51d9"


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def main() -> dict:
    package = v7.package()
    baseline = SOURCE.read_bytes()
    if digest(baseline) != SOURCE_SHA256:
        raise RuntimeError("GD10 guest source differs")
    stage = package["by_index"][11]
    start = 16 + int(stage["target_vma"], 16)
    desired = (v7.PACKAGE / "GCFIXD.data.bin").read_bytes()[11 * 256:12 * 256]
    if (digest(desired) != stage["content_sha256"] or
            baseline[start:start + 256] != b"\xff" * 256):
        raise RuntimeError("GD11 target source differs")
    partial = bytearray(desired)
    partial[next(i for i, x in enumerate(desired) if x != 255)] = 255
    incompatible = bytearray(desired)
    incompatible[next(i for i, x in enumerate(desired) if x & 1)] = 0
    cases = (("erased", b"\xff" * 256, 75),
             ("compatible_partial", bytes(partial), 75),
             ("complete", desired, 76),
             ("incompatible", bytes(incompatible), 75))
    output = Path(tempfile.mkdtemp(prefix="v7-GD11-recovery-status-", dir=ROOT / ".build"))
    observed = {}
    for name, block, expected in cases:
        directory = output / name
        directory.mkdir()
        source = bytearray(baseline)
        source[start:start + 256] = block
        fixture = directory / "source.flash"
        fixture.write_bytes(source)
        guest = GuestDesktop(directory, fixture)
        screenshot = guest.run_program(v7.PACKAGE / "GDNEXT.py", "GDNEXT",
                                       f"gd11-recovery-{name}")
        status = decode(screenshot)
        guest.cleanup("GDNEXT")
        after = guest.flash.read_bytes()
        if (status != expected or after[PERSISTENT] != bytes(source)[PERSISTENT] or
                after[SIGNED] != baseline[SIGNED] or guest.ram_name is not None):
            raise RuntimeError(f"GD11 {name} status or read-only boundary differs: {status}")
        observed[name] = {"GDNEXT": status, "screenshot_sha256": digest(screenshot.read_bytes())}
    result = {"source_flash_sha256": SOURCE_SHA256,
              "GDNEXT_sha256": v7.GDNEXT_SHA256,
              "observed": observed,
              "guest_persistent_and_signed_unchanged": True,
              "physical_usb_used": False,
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
