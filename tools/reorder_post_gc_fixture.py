"""Model the hardware's 544-byte post-GC Archive record-order difference.

This rearranges whole records only in a disposable emulator flash copy. It
does not claim the reconstructed Archive matches every physical byte.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct

from audit_launcher_registry import ROOT
from build_segmented_app_installer import fnv1a
from probe_current_icon_gc import records
from probe_gc_boot_app import active_payloads


OLD_GCBOOT_DATA = 0x00FC0914
OLD_GCBOOT_HEADER = 0x00FC1914
OLD_APPVAR_DATA = 0x00FC3FC4
OLD_APPVAR_END = 0x00FC41E4
SHIFT = 544


def build(source: Path, output: Path) -> dict:
    original = source.resolve().read_bytes()
    old = records(original)
    gcboot = old["GCBOOT"]
    appvar = old["E?D?S"]
    if (gcboot["data"], gcboot["header"], gcboot["length"],
            appvar["data"], appvar["header"], appvar["length"]) != (
            OLD_GCBOOT_DATA, OLD_GCBOOT_HEADER, 4096,
            OLD_APPVAR_DATA, OLD_APPVAR_END - 44, 500):
        raise RuntimeError("source Archive order changed")
    if fnv1a(original[16 + OLD_GCBOOT_DATA:16 + OLD_GCBOOT_HEADER + 44]) != 0xBC55A030:
        raise RuntimeError("source GCBOOT fingerprint changed")
    moved = bytearray(original)
    app_block = original[16 + OLD_GCBOOT_DATA:16 + OLD_APPVAR_DATA]
    appvar_block = original[16 + OLD_APPVAR_DATA:16 + OLD_APPVAR_END]
    if len(appvar_block) != SHIFT:
        raise RuntimeError("AppVar record is not 544 bytes")
    moved[16 + OLD_GCBOOT_DATA:16 + OLD_GCBOOT_DATA + SHIFT] = appvar_block
    moved[16 + OLD_GCBOOT_DATA + SHIFT:16 + OLD_APPVAR_END] = app_block
    moved = bytes(moved)
    if active_payloads(moved) != active_payloads(original):
        raise RuntimeError("reorder changed an active record")
    scan = records(moved)
    if (scan["GCBOOT"]["data"], scan["GCBOOT"]["header"],
            scan["E?D?S"]["data"], scan["E?D?S"]["header"]) != (
            OLD_GCBOOT_DATA + SHIFT, OLD_GCBOOT_HEADER + SHIFT,
            OLD_GCBOOT_DATA, OLD_GCBOOT_DATA + 500):
        raise RuntimeError("reordered Archive chain is wrong")
    sampled = [struct.unpack_from("<I", moved, 16 + OLD_GCBOOT_HEADER + offset)[0]
               for offset in (0, 4, 16, 28, 32, 36)]
    expected = (0xE7833001, 0x4A222120, 0xE9C24822,
                0x4B200343, 0xE9C261D7, 0x23013705)
    if tuple(sampled) != expected:
        raise RuntimeError("reorder does not match the six physical header-probe words")
    wrong_data = moved[16 + OLD_GCBOOT_DATA:16 + OLD_GCBOOT_HEADER]
    wrong_header = moved[16 + OLD_GCBOOT_HEADER:16 + OLD_GCBOOT_HEADER + 44]
    observed = (fnv1a(wrong_data), fnv1a(wrong_header),
                fnv1a(wrong_data + wrong_header))
    if observed[1] != 0x47CED16D:
        raise RuntimeError("reorder does not match the physical 44-byte code slice")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(moved)
    summary = {
        "source_flash": str(source.resolve()),
        "output_flash": str(output.resolve()),
        "gcboot_header_vma": hex(scan["GCBOOT"]["header"]),
        "appvar_header_vma": hex(scan["E?D?S"]["header"]),
        "observed_header_probe_words": [hex(value) for value in sampled],
        "observed_wrong_span_fnv": [hex(value) for value in observed],
        "physical_wrong_span_fnv": ["0x287823ea", "0x47ced16d", "0xc531fdea"],
        "wrong_data_span_matches_physical": observed[0] == 0x287823EA,
        "active_records_unchanged": True,
        "signed_images_unchanged":
            moved[16 + 0x380000:16 + 0x680000] ==
            original[16 + 0x380000:16 + 0x680000],
        "output_sha256": hashlib.sha256(moved).hexdigest(),
        "scope": "layout hypothesis, not exact physical flash; lower data fingerprint differs",
    }
    (output.parent / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                                 encoding="utf-8")
    return summary


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path,
                        nargs="?", default=ROOT / ".build/post-gc-fixture-7qagsecs/working.flash")
    parser.add_argument("--output", type=Path,
                        default=ROOT / ".build/post-gc-order-hypothesis/working.flash")
    args = parser.parse_args()
    print(json.dumps(build(args.source, args.output), indent=2))
