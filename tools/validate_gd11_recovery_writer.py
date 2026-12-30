"""Exercise a distinct GD11 recovery writer on disposable emulator flash only.

The interrupted case starts from a synthetic partially programmed target. It
tests refusal to resume; it does not emulate loss of power during a flash call.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import tempfile

from PIL import Image

from audit_launcher_registry import ROOT
from resident_status_ocr import BY_PATTERN, bitmap, digit_pattern
from validate_resident_v7_desktop_guest import GuestDesktop, PERSISTENT, SIGNED
import run_resident_v7_usb as v7


SOURCE = ROOT / ".build/v7-GD10-desktop-guest-iauz8g8s/working.flash"
SOURCE_SHA256 = "6bdabcffd3daa13e096b4e7e71364c3b38e779d15c88ce866f223f69be4b51d9"
DEFAULT_CANDIDATE = ROOT / ".build/v7-gd11-recovery-candidate-v2"


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def native_result(path: Path) -> int:
    """Decode exactly one NATIVE two-digit line, with the pinned screen font."""
    with Image.open(path) as source, Image.open(v7.NATIVE42_REFERENCE) as reference:
        image = source.convert("RGB")
        known = reference.convert("RGB")
    if image.size != (320, 240) or known.size != image.size:
        raise RuntimeError("native screenshot dimensions changed")
    prefix = digest(bitmap(known, 5, 100, 70))
    matches = [y for y in range(229)
               if digest(bitmap(image, 5, y, 70)) == prefix]
    if len(matches) != 1:
        raise RuntimeError("expected exactly one NATIVE result line")
    y = matches[0]
    digits = [BY_PATTERN.get(digit_pattern(image, x, y)) for x in (75, 85)]
    if None in digits:
        raise RuntimeError("NATIVE result has an unknown digit")
    return digits[0] * 10 + digits[1]


def first_one_bit(raw: bytes) -> int:
    return next(i for i, value in enumerate(raw) if value & 1)


def main(candidate: Path) -> dict:
    metadata = v7.package()
    stage = metadata["by_index"][11]
    manifest_path = candidate / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    program = candidate / "GDR11.py"
    source = candidate / "GDR11.S"
    if (manifest.get("stage") != 11 or
            manifest.get("target_vma") != stage["target_vma"] or
            manifest.get("target_bytes") != 256 or
            manifest.get("target_sha256") != stage["content_sha256"] or
            manifest.get("original_program_sha256") !=
                stage["program_sha256"] or
            manifest.get("program_sha256") != digest(program.read_bytes()) or
            manifest.get("source_sha256") != digest(source.read_bytes()) or
            Path(manifest.get("program", "")).resolve() != program.resolve() or
            manifest.get("scope") != "offline recovery candidate; hardware disabled"):
        raise RuntimeError("recovery candidate differs from the pinned v7 block")
    original = SOURCE.read_bytes()
    if digest(original) != SOURCE_SHA256:
        raise RuntimeError("post-GD10 disposable source differs")
    target = 16 + int(stage["target_vma"], 16)
    expected = (v7.PACKAGE / "GCFIXD.data.bin").read_bytes()[11 * 256:12 * 256]
    if (len(expected) != 256 or digest(expected) != stage["content_sha256"] or
            original[target:target + 256] != bytes([255]) * 256):
        raise RuntimeError("GD11 guest source or target differs")

    # A partially programmed target represents an interrupted earlier write.
    interrupted = bytearray(bytes([255]) * 256)
    interrupted[:64] = expected[:64]
    occupied = bytearray(bytes([255]) * 256)
    bit = first_one_bit(expected)
    occupied[bit] = 0
    damaged_prefix = bytearray(original)
    prefix = original[target - 256:target]
    damaged_prefix[target - 256 + first_one_bit(prefix)] = 0
    cases = {
        "erased": original,
        "occupied": original[:target] + bytes(occupied) + original[target + 256:],
        "interrupted_partial": original[:target] + bytes(interrupted) + original[target + 256:],
        "already_complete": original[:target] + expected + original[target + 256:],
        "prefix_tampered": bytes(damaged_prefix),
    }
    expected_codes = {"erased": 42, "occupied": 45,
                      "interrupted_partial": 45, "already_complete": 45,
                      "prefix_tampered": 46}
    output = Path(tempfile.mkdtemp(prefix="v7-GD11-recovery-writer-", dir=ROOT / ".build"))
    observed = {}
    for name, contents in cases.items():
        folder = output / name
        folder.mkdir()
        fixture = folder / "source.flash"
        fixture.write_bytes(contents)
        guest = GuestDesktop(folder, fixture)
        before = guest.flash.read_bytes()
        screen = guest.run_program(program, "GDR11", f"gd11-recovery-{name}")
        code = native_result(screen)
        guest.cleanup("GDR11")
        after = guest.flash.read_bytes()
        if after[SIGNED] != before[SIGNED] or guest.ram_name is not None:
            raise RuntimeError(f"{name}: signed image or RAM cleanup differs")
        if code != expected_codes[name]:
            raise RuntimeError(f"{name}: expected NATIVE {expected_codes[name]}, got {code}")
        if name == "erased":
            if (after[target:target + 256] != expected or
                    after[PERSISTENT.start:target] != before[PERSISTENT.start:target] or
                    after[target + 256:PERSISTENT.stop] !=
                    before[target + 256:PERSISTENT.stop]):
                raise RuntimeError("erased case did not make one exact block write")
        elif after[PERSISTENT] != before[PERSISTENT]:
            raise RuntimeError(f"{name}: recovery writer accepted a damaged target or prefix")
        observed[name] = {"NATIVE": code,
                          "persistent_flash_changed": after[PERSISTENT] != before[PERSISTENT],
                          "screenshot_sha256": digest(screen.read_bytes())}

    result = {"scope": "disposable emulator only; no physical USB",
              "candidate_sha256": digest(program.read_bytes()),
              "source_flash_sha256": SOURCE_SHA256,
              "target_sha256": stage["content_sha256"],
              "observed": observed,
              "signed_image_unchanged": True,
              "interrupted_case": "synthetic 64-byte partial target, not a runtime power loss",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path, default=DEFAULT_CANDIDATE)
    args = parser.parse_args()
    print(json.dumps(main(args.candidate), indent=2))
