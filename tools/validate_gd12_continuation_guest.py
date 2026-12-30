"""Exercise pinned GD12 continuation on disposable post-GDR11 guest flash.

The successful path runs real emulator guest USB transfer, keys, screenshot
OCR, and flash execution. The occupied control is synthetic and only checks
the writer's refusal. No physical port or calculator is used.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT
from resident_block_ocr import decode_block
from resident_status_ocr import decode as decode_status
from validate_gd11_recovery_writer import SOURCE as GD10_SOURCE, SOURCE_SHA256, native_result
from validate_resident_v7_desktop_guest import GuestDesktop, PERSISTENT, SIGNED
import run_resident_v7_usb as v7


SOURCE = ROOT / ".build/gd11-entry-guest-agt22lgv/evidence/working.flash"
SOURCE_SUMMARY = ROOT / ".build/gd11-entry-guest-agt22lgv/summary.json"
SOURCE_SHA256_GD11 = "7d21bc8616267e47c82b3d5fb5ee3f5e17b19f5aa0f703a8d40ff2a6e3a7848e"
PROBE = ROOT / ".build/v7-next-block-probe-12-offline/GDBK12.py"
PROBE_MANIFEST = PROBE.parent / "manifest.json"
PROBE_SHA256 = "ec112c91d392cba338d22480e4cf8597e6a655d6a712d88d6374811f4a980ff8"


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def first_one_bit(raw: bytes) -> int:
    return next(i for i, value in enumerate(raw) if value & 1)


def run_program(guest: GuestDesktop, program: Path, name: str, label: str,
                decoder) -> tuple[int, str]:
    screen = guest.run_program(program, name, label)
    value = decoder(screen)
    guest.cleanup(name)
    if guest.ram_python_names():
        raise RuntimeError(f"{name} remained in guest RAM after cleanup")
    return value, digest(screen.read_bytes())


def main() -> dict:
    metadata = v7.package()
    gd11 = metadata["by_index"][11]
    gd12 = metadata["by_index"][12]
    summary = json.loads(SOURCE_SUMMARY.read_text(encoding="utf-8"))
    source = SOURCE.read_bytes()
    prior = GD10_SOURCE.read_bytes()
    probe_manifest = json.loads(PROBE_MANIFEST.read_text(encoding="utf-8"))
    writer = v7.PACKAGE / "stage-12-data.py"
    status = v7.PACKAGE / "GDNEXT.py"
    data = (v7.PACKAGE / "GCFIXD.data.bin").read_bytes()
    gd11_target = 16 + int(gd11["target_vma"], 16)
    target = 16 + int(gd12["target_vma"], 16)
    gd11_expected = data[11 * 256:12 * 256]
    expected = data[12 * 256:13 * 256]
    if (digest(source) != SOURCE_SHA256_GD11 or
            digest(prior) != SOURCE_SHA256 or
            summary.get("postflight", {}).get("GDNEXT") != 76 or
            summary.get("writer") != "GDR11v2 NATIVE 42" or
            source[gd11_target:gd11_target + 256] != gd11_expected or
            source[PERSISTENT.start:gd11_target] !=
            prior[PERSISTENT.start:gd11_target] or
            source[gd11_target + 256:PERSISTENT.stop] !=
            prior[gd11_target + 256:PERSISTENT.stop]):
        raise RuntimeError("saved source is not the pinned post-GDR11 guest flash")
    if (gd12["index"] != 12 or gd12["bytes"] != 256 or
            probe_manifest.get("stage") != 12 or
            probe_manifest.get("target_vma") != gd12["target_vma"] or
            probe_manifest.get("target_sha256") != gd12["content_sha256"] or
            probe_manifest.get("program_sha256") != PROBE_SHA256 or
            digest(PROBE.read_bytes()) != PROBE_SHA256 or
            digest(writer.read_bytes()) != gd12["program_sha256"] or
            digest(expected) != gd12["content_sha256"] or
            digest(status.read_bytes()) != v7.GDNEXT_SHA256 or
            source[target:target + 256] != bytes([255]) * 256):
        raise RuntimeError("GD12 program pins or erased target differ")

    output = Path(tempfile.mkdtemp(prefix="gd12-continuation-guest-", dir=ROOT / ".build"))
    success_dir = output / "success"
    success_dir.mkdir()
    fixture = success_dir / "source.flash"
    fixture.write_bytes(source)
    guest = GuestDesktop(success_dir, fixture)
    pre_status, pre_status_screen = run_program(
        guest, status, "GDNEXT", "gd12-pre-status", decode_status)
    pre_block, pre_block_screen = run_program(
        guest, PROBE, "GDBK12", "gd12-pre-block", decode_block)
    if (pre_status != 76 or pre_block != 42 or
            guest.flash.read_bytes()[PERSISTENT] != source[PERSISTENT]):
        raise RuntimeError("GD12 read-only guest preflight differs")
    write_code, writer_screen = run_program(
        guest, writer, "GD12", "gd12-writer", native_result)
    after = guest.flash.read_bytes()
    if (write_code != 42 or after[target:target + 256] != expected or
            after[PERSISTENT.start:target] != source[PERSISTENT.start:target] or
            after[target + 256:PERSISTENT.stop] != source[target + 256:PERSISTENT.stop] or
            after[SIGNED] != source[SIGNED]):
        raise RuntimeError("GD12 writer did not change only its 256-byte block")
    post_status, post_status_screen = run_program(
        guest, status, "GDNEXT", "gd12-post-status", decode_status)
    if post_status != 77 or guest.flash.read_bytes()[PERSISTENT] != after[PERSISTENT]:
        raise RuntimeError("GD12 guest postflight differs")

    occupied = bytearray(source)
    bit = first_one_bit(expected)
    occupied[target + bit] = 0
    occupied_dir = output / "occupied"
    occupied_dir.mkdir()
    occupied_fixture = occupied_dir / "source.flash"
    occupied_fixture.write_bytes(occupied)
    occupied_guest = GuestDesktop(occupied_dir, occupied_fixture)
    refusal_code, refusal_screen = run_program(
        occupied_guest, writer, "GD12", "gd12-occupied-writer", native_result)
    if (refusal_code == 42 or
            occupied_guest.flash.read_bytes()[PERSISTENT] != bytes(occupied)[PERSISTENT]):
        raise RuntimeError("GD12 writer accepted an occupied target")

    result = {
        "scope": "disposable emulator guest only; no physical USB",
        "source_sha256": SOURCE_SHA256_GD11,
        "GD12_probe_sha256": PROBE_SHA256,
        "GD12_writer_sha256": gd12["program_sha256"],
        "success": {"GDNEXT_before": pre_status, "GDBK12_before": pre_block,
                    "NATIVE": write_code, "GDNEXT_after": post_status,
                    "screens_sha256": [pre_status_screen, pre_block_screen,
                                       writer_screen, post_status_screen],
                    "signed_image_unchanged": True,
                    "persistent_delta": "exactly GD12 256-byte block"},
        "occupied": {"NATIVE": refusal_code, "flash_unchanged": True,
                     "screenshot_sha256": refusal_screen,
                     "fixture": "synthetic one-byte programmed target"},
        "guest_limit": "RAM Python deletion is modeled by GuestDesktop",
        "evidence_dir": str(output),
    }
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                            encoding="utf-8")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
