"""Focused read-only guest controls for source-generated GD02 block probe."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT
from build_resident_v7_block_probe import build
from resident_block_ocr import decode_block
from validate_resident_v7_desktop_guest import GuestDesktop, PERSISTENT
import run_resident_v7_usb as v7


SOURCE = ROOT / ".build/v7-stage1-guest-vk7lkftm/guest/working.flash"
SOURCE_SHA256 = "b98d2028d32bdb5c8c18219b2a9db50d7436fe9de687951e5d9c248a6246d223"


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def main() -> None:
    metadata = v7.package()
    original = SOURCE.read_bytes()
    if digest(original) != SOURCE_SHA256:
        raise RuntimeError("pinned GD01 guest fixture differs")
    output = Path(tempfile.mkdtemp(prefix="v7-block-probe-", dir=ROOT / ".build"))
    probe = build(2, output / "built")
    rebuilt = build(2, output / "rebuilt")
    if probe["program_sha256"] != rebuilt["program_sha256"]:
        raise RuntimeError("GD02 probe is not reproducible")
    begin = 16 + int(metadata["by_index"][2]["target_vma"], 16)
    data = (v7.PACKAGE / "GCFIXD.data.bin").read_bytes()[512:768]
    if original[begin:begin + 256] != b"\xff" * 256 or data[0] == 0:
        raise RuntimeError("GD02 fixture or first target byte differs")
    cases: dict[str, int] = {"erased": 42, "partial": 43, "complete": 44,
                              "bad-prefix": 45, "incompatible": 46}
    results = {}
    for name, expected in cases.items():
        image = bytearray(original)
        if name == "partial":
            image[begin] = data[0]
        elif name == "complete":
            image[begin:begin + 256] = data
        elif name == "bad-prefix":
            image[begin - 256] ^= 1
        elif name == "incompatible":
            image[begin] = 0
        case = output / name
        case.mkdir()
        source = case / "source.flash"
        source.write_bytes(image)
        guest = GuestDesktop(case, source)
        screen = guest.run_program(Path(probe["program"]), "GDBK02",
                                   f"GD02-{name}")
        actual = decode_block(screen)
        if (actual != expected or
                guest.flash.read_bytes()[PERSISTENT] != bytes(image)[PERSISTENT]):
            raise RuntimeError(f"GD02 {name} probe changed flash or returned {actual}")
        results[name] = {"status": actual, "screenshot_sha256": digest(screen.read_bytes())}
        print(f"{name}: GDBLOCK {actual}", flush=True)
    summary = {"source_sha256": SOURCE_SHA256,
               "program_sha256": probe["program_sha256"],
               "reproducible": True, "cases": results,
               "persistent_flash_unchanged": True,
               "physical_usb_used": False, "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
