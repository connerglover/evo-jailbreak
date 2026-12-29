"""Rebuild a disposable 16-record emulator Archive from verified device exports.

The ten user records are transferred through the guest USB stack. The six
already-validated exploit records are copied from the emulator icon fixture.
This is a reconstruction, not a dump of the calculator's full flash.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess

from audit_launcher_registry import ROOT, audit
from build_segmented_app_installer import fnv1a
from probe_current_icon_gc import SOURCE


INVENTORY = ROOT / ".build/hardware-archive-inventory-2026-12-28/inventory.json"
HASHES = ROOT / ".build/hardware-archive-export-2026-12-28/icon-upgrade-data-verification.json"
EXPORTS = ROOT / ".build/hardware-archive-export-2026-12-28"
EXPORT_VERIFICATION = EXPORTS / "verification.json"
FILES = [*(f"Image{i}.8ca2" for i in range(1, 8)),
         "TI_DRAW.8mp2", "TI_IMAGE.8mp2", "EzDcSave.8xv2"]
USER_END = 0x00FC3F98
EXPLOIT_START = 0x00FC12BC
EXPLOIT_END = USER_END + 44


def check_records(image: bytes, count: int) -> list[dict]:
    inventory = json.loads(INVENTORY.read_text(encoding="utf-8"))["records"]
    hashes = json.loads(HASHES.read_text(encoding="utf-8"))["records"]
    cursor = 0x00FFFFD4
    result = []
    for index in range(count):
        header = image[16 + cursor:16 + cursor + 44]
        if header[:4] != b"2TE#" or header[4] != 255:
            raise RuntimeError(f"record {index}: active Archive header missing")
        length = struct.unpack_from("<I", header, 16)[0]
        data_start = cursor - ((length + 3) & ~3)
        actual_hash = fnv1a(image[16 + data_start + 8:16 + data_start + length])
        expected_hash = int(hashes[index]["payload_fnv1a32"], 16)
        if actual_hash != expected_hash:
            raise RuntimeError(f"record {index}: payload differs from physical read-only hash")
        if index < 12:
            known = inventory[index]
            if (cursor != int(known["header_vma"], 16) or
                    length != known["data_bytes"] or
                    fnv1a(header) != int(known["header_fnv1a32"], 16)):
                raise RuntimeError(f"record {index}: header differs from physical inventory")
        result.append({"index": index, "header_vma": f"0x{cursor:08x}",
                       "payload_fnv1a32": f"0x{actual_hash:08x}"})
        cursor = data_start - 44
    expected_end = USER_END if count == 10 else 0x00FC1290
    if cursor != expected_end:
        raise RuntimeError(f"Archive ends at {cursor:#x}, expected {expected_end:#x}")
    return result


def build(output: Path, prepared: Path | None) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    audit(bundle)
    flash = output / "working.flash"
    verified = json.loads(EXPORT_VERIFICATION.read_text(encoding="utf-8"))["exports"]
    for name, record in zip(FILES, verified, strict=True):
        if hashlib.sha256((EXPORTS / name).read_bytes()).hexdigest() != record["sha256"]:
            raise RuntimeError(f"{name}: saved device export changed")
    if prepared is None:
        cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
        sender = ROOT / "target/release/evo-jailbreak.exe"
        subprocess.run([str(cli), "provision", str(bundle), "--flash-file", str(flash)],
                       check=True)
        for name in FILES:
            subprocess.run([str(sender), str(bundle), str(flash), str(EXPORTS / name),
                            "UNUSED", str(output / f"send-{name}.state"),
                            "--native-file"], check=True)
    else:
        shutil.copyfile(prepared.resolve(), flash)
    image = bytearray(flash.read_bytes())
    check_records(image, 10)
    source = SOURCE.read_bytes()
    signed_region = slice(16 + 0x380000, 16 + 0x680000)
    if image[signed_region] != source[signed_region]:
        raise RuntimeError("source and provisioned signed images differ")
    region = slice(16 + EXPLOIT_START, 16 + EXPLOIT_END)
    if image[region] != b"\xff" * (EXPLOIT_END - EXPLOIT_START):
        raise RuntimeError("exploit target is not erased")
    image[region] = source[region]
    records = check_records(image, 16)
    flash.write_bytes(image)
    result = {"records": records,
              "first_ten_guest_transferred_from_device_exports": True,
              "first_twelve_headers_match_device_inventory": True,
              "all_sixteen_data_hashes_match_device_probe": True,
              "signed_images_sha256": hashlib.sha256(
                  image[16 + 0x380000:16 + 0x680000]).hexdigest(),
              "flash": str(flash),
              "scope": "reconstructed disposable emulator flash; no physical flash dump"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                          encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--prepared-ten-record-flash", type=Path)
    args = parser.parse_args()
    print(json.dumps(build(args.output.resolve(), args.prepared_ten_record_flash), indent=2))


if __name__ == "__main__":
    main()
