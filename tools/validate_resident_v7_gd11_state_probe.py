"""Disposable guest controls for the target-only, read-only GD11 state probe."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT
from resident_block_ocr import decode_block
from validate_resident_v7_desktop_guest import GuestDesktop, PERSISTENT, SIGNED
import build_resident_v7_gd11_state_probe as builder
import run_resident_v7_usb as v7


SOURCE = ROOT / ".build/v7-GD10-desktop-guest-iauz8g8s/working.flash"
SOURCE_SHA256 = "6bdabcffd3daa13e096b4e7e71364c3b38e779d15c88ce866f223f69be4b51d9"
PROBE = ROOT / ".build/v7-gd11-target-state-probe/GD11ST.py"
PROBE_SHA256 = "bfa05240669307b5d3702fd8abfaa073f23112e0d691cf9503a80f0be5d2313b"
SOURCE_C_SHA256 = "509045620f59353de41920163b91ba17198fc2ab46aa3febf2689e7390fb7cb5"
MANIFEST_SHA256 = "948f415bb3279f997baafbf4e6bce7b070f50ee812086ef525c768f300bb227e"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    metadata = v7.package()
    stage = metadata["by_index"][11]
    probe_dir = PROBE.parent
    if (digest(SOURCE.read_bytes()) != SOURCE_SHA256 or
            digest(PROBE.read_bytes()) != PROBE_SHA256 or
            digest((probe_dir / "GD11ST.c").read_bytes()) != SOURCE_C_SHA256 or
            digest((probe_dir / "manifest.json").read_bytes()) != MANIFEST_SHA256):
        raise RuntimeError("pinned GD10 source or source-generated probe differs")
    manifest = json.loads((probe_dir / "manifest.json").read_text(encoding="utf-8"))
    if (manifest["target_sha256"] != stage["content_sha256"] or
            manifest["program_sha256"] != PROBE_SHA256 or
            manifest["source_sha256"] != SOURCE_C_SHA256):
        raise RuntimeError("GD11 source-generated manifest differs")
    output = Path(tempfile.mkdtemp(prefix="v7-GD11-state-guest-", dir=ROOT / ".build"))
    data = (v7.PACKAGE / "GCFIXD.data.bin").read_bytes()
    expected = data[11 * 256:12 * 256]
    start = 16 + int(stage["target_vma"], 16)
    baseline = SOURCE.read_bytes()
    if baseline[start:start + 256] != bytes([255]) * 256:
        raise RuntimeError("GD10 guest source GD11 target is not erased")
    partial = bytearray(expected)
    non_erased = [i for i, value in enumerate(expected) if value != 255]
    if len(non_erased) < 2:
        raise RuntimeError("GD11 data cannot furnish a partial fixture")
    partial[non_erased[0]] = 255
    incompatible = bytearray(expected)
    one_bit = next(i for i, value in enumerate(expected) if value & 1)
    incompatible[one_bit] = 0
    cases = (("erased", bytes([255]) * 256, 42),
             ("compatible_partial", bytes(partial), 43),
             ("complete", expected, 44),
             ("incompatible", bytes(incompatible), 46))
    observed = {}
    for name, block, code in cases:
        directory = output / name
        directory.mkdir()
        source = bytearray(baseline)
        source[start:start + 256] = block
        fixture = directory / "source.flash"
        fixture.write_bytes(source)
        guest = GuestDesktop(directory, fixture)
        screen = guest.run_program(PROBE, "GD11ST", f"gd11-state-{name}")
        actual = decode_block(screen)
        guest.cleanup("GD11ST")
        after = guest.flash.read_bytes()
        if (actual != code or after[PERSISTENT] != bytes(source)[PERSISTENT] or
                after[SIGNED] != baseline[SIGNED] or guest.ram_name is not None):
            raise RuntimeError(f"GD11 {name} guest result or read-only boundary differs: {actual}")
        observed[name] = actual
    result = {"source_flash_sha256": SOURCE_SHA256,
              "probe_sha256": PROBE_SHA256,
              "target_sha256": stage["content_sha256"],
              "observed": observed,
              "guest_signed_and_persistent_bytes_unchanged": True,
              "physical_usb_used": False,
              "physical_writer_enabled": False,
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
