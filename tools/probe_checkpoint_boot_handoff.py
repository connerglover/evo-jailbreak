"""Host-append an experimental boot-time checkpoint reader on emulator flash.

This is not an installer or a hardware payload. The 6,144-byte GCFIXC record
copies a validated selector into RAM during boot and saves its tagged result.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import tempfile

from audit_launcher_registry import ROOT, audit
from build_checkpoint_append_probe import FIXTURE_MANIFEST
from build_gc_boot_record import build as build_record
from probe_current_icon_gc import records
from probe_evop_runner import boot, launch
from probe_launcher_capacity import read_ram
from validate_archive_chain import host_chain
from validate_layout_app_installer import EVO_COLOR_SHA256
from validate_unsigned_archive_app import SMARTPAD_OPEN_SHA256


SOURCES = {
    "none": ROOT / ".build/gc-fix14-tcng4mv1/working.flash",
    "checkpoint": ROOT / ".build/checkpoint-gcfixb-cbohux91/working.flash",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-flash", type=Path,
                        help="override the checkpoint fixture for a new emulator control")
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="checkpoint-boot-handoff-",
                                    dir=ROOT / ".build"))
    data, meta, record_info = build_record(
        output / "record-build", runner=True, restore_15=True,
        checkpoint_manifest=FIXTURE_MANIFEST)
    data, meta = bytearray(data), bytearray(meta)
    data[20:28] = b"GCFIXC\0\0"
    struct.pack_into("<8H", meta, 28,
                     *(0xE800 + ord(ch) - ord("A") for ch in "GCFIXC"), 0, 0)
    cases = {}
    sources = ({"checkpoint": args.source_flash} if args.source_flash else SOURCES)
    for label, source in sources.items():
        flash = output / f"{label}.flash"
        shutil.copyfile(source, flash)
        image = bytearray(flash.read_bytes())
        prior = records(image)
        if prior["GCFIXB"]["status"] != 255 or prior["GCFIXB"]["length"] != 4096:
            raise RuntimeError(f"{label}: source lacks active GCFIXB")
        free = host_chain(image)[2]
        start = free - len(data)
        if image[16 + start:16 + free + 44] != b"\xff" * (len(data) + 44):
            raise RuntimeError(f"{label}: experimental target is occupied")
        image[16 + start:16 + free] = data
        image[16 + free:16 + free + 44] = meta
        image[16 + prior["GCFIXB"]["header"] + 4] = 0
        flash.write_bytes(image)
        state = records(image)
        if (state["GCFIXB"]["status"] != 0 or
                state["GCFIXC"]["status"] != 255 or
                state["GCFIXC"]["length"] != 6144):
            raise RuntimeError(f"{label}: host fixture has wrong statuses")
        cold = boot(output, f"{label}-home", cli, bundle, flash)
        ram = read_ram(cli, bundle, flash, cold,
                       {"checkpoint": (0x20140658, 4)})
        actual = struct.unpack("<I", ram["checkpoint"])[0]
        expected = (((0x1000000 | (23 << 8) | 7) << 1) | 1
                    if label == "checkpoint" else (43 << 1) | 1)
        if actual != expected:
            raise RuntimeError(
                f"{label}: boot selector returned {actual:#x}, expected {expected:#x}")
        launch(output, f"{label}-evocolor", cli, bundle, flash, cold,
               "down down down down enter wait=300")
        launch(output, f"{label}-smartpad", cli, bundle, flash, cold,
               "down down down right right enter wait=300")
        if (hashlib.sha256((output / f"{label}-evocolor.png").read_bytes()).hexdigest()
                != EVO_COLOR_SHA256 or
                hashlib.sha256((output / f"{label}-smartpad.png").read_bytes()).hexdigest()
                != SMARTPAD_OPEN_SHA256):
            raise RuntimeError(f"{label}: App launch changed")
        cases[label] = {"boot_selector_tag": f"0x{actual:08x}",
                        "cold_boot_and_both_apps_open": True,
                        "free_header_before_append": free,
                        "new_record_header": free,
                        "new_record_length": len(data),
                        "guest_flash": str(flash)}
    summary = {"cases": cases,
               "selector_bytes": record_info["selector_bytes"],
               "hook_bytes": record_info["hook_bytes"],
               "scope": "host-created emulator-only GCFIXC experiment; no guest install or hardware",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
