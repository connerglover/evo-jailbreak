"""Build a read-only next-stage probe for the measured GCFIXD package."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT
from build import bytes_literal, compile_payload
from build_segmented_app_installer import fnv1a


PACKAGE = ROOT / ".build/resident-distinct-postgc-candidate-v4"
SOURCE = ROOT / ".build/resident-gc-final-gc-8sz93dfm/working.flash"


def build(output: Path, package: Path = PACKAGE, source_path: Path = SOURCE) -> dict:
    package, source_path = package.resolve(), source_path.resolve()
    manifest = json.loads((package / "manifest.json").read_text(encoding="utf-8"))
    source = source_path.read_bytes()
    if (manifest.get("target_name") != "GCFIXD" or
            hashlib.sha256(source).hexdigest() != manifest["source_flash_sha256"]):
        raise RuntimeError("package is not bound to the measured source fixture")
    data = (package / "GCFIXD.data.bin").read_bytes()
    header = (package / "GCFIXD.header.bin").read_bytes()
    start, new_header = manifest["target_data_vma"], manifest["target_header_vma"]
    old = [e for e in entries(source) if e.name == "GCFIXB" and e.status == 255
           and e.length == 4096]
    apps = [e for e in entries(source) if e.name in ("APPIMG", "EVCAPP", "ICOAPP")
            and e.status == 255]
    if (len(data) != 12288 or len(header) != 44 or len(old) != 1 or
            len(apps) != 3 or start + len(data) != new_header or
            old[0].data - 44 != new_header):
        raise RuntimeError("package layout or required records changed")
    old_record = bytearray(source[16 + old[0].data:16 + old[0].header + 44])
    retired = bytearray(old_record)
    retired[4096 + 4] = 0
    blocks = [fnv1a(data[i * 256:(i + 1) * 256]) for i in range(48)]
    erased_tail = fnv1a(bytes([255]) * 40)
    erased_block = fnv1a(bytes([255]) * 256)
    replacements = {
        "@OLD_HEADER@": f"0x{old[0].header:08x}",
        "@NEW_HEADER@": f"0x{new_header:08x}",
        "@NEW_DATA@": f"0x{start:08x}",
        "@OLD_FNV@": f"0x{fnv1a(old_record):08x}",
        "@RETIRED_OLD_FNV@": f"0x{fnv1a(retired):08x}",
        "@NEW_RECORD_FNV@": f"0x{fnv1a(data + header):08x}",
        "@TAIL_FNV@": f"0x{fnv1a(header[4:]):08x}",
        "@ERASED_TAIL_FNV@": f"0x{erased_tail:08x}",
        "@ERASED_BLOCK_FNV@": f"0x{erased_block:08x}",
        "@BLOCK_ASSIGNMENTS@": "\n".join(
            f"    block_fnv[{i}] = 0x{value:08x}u;" for i, value in enumerate(blocks)),
        "@APP_ASSIGNMENTS@": "\n".join(
            f"    app_header[{i}] = 0x{app.header:08x}u;\n"
            f"    app_fnv[{i}] = 0x{fnv1a(source[16 + app.header:16 + app.header + 44]):08x}u;"
            for i, app in enumerate(apps)),
    }
    template = (ROOT / "payload/archive_resident_upgrade_status.c.in").read_text(
        encoding="utf-8")
    for key, value in replacements.items():
        if template.count(key) != 1:
            raise RuntimeError(f"status template placeholder {key} changed")
        template = template.replace(key, value)
    scratch = output.parent / "status-build"
    scratch.mkdir(parents=True, exist_ok=True)
    code = scratch / "status.c"
    code.write_text(template, encoding="utf-8")
    native, _ = compile_payload(code, scratch / "native")
    loader = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    original = "    print('NATIVE', entry())"
    # Keep the Python loader's allocation layout simple: extra Python result
    # branches made this exact transfer fail its reclaimed-block check.
    # Native values 64..114 mean stage 0..50; 128 means complete.
    replacement = "    print('GDNEXT', entry())"
    if loader.count(original) != 1:
        raise RuntimeError("loader result line changed")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("# Read-only GCFIXD migration status.\n" +
                      loader.replace("__PAYLOAD_BYTES__", bytes_literal(native))
                            .replace(original, replacement), encoding="utf-8")
    return {"program": str(output),
            "program_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
            "native_bytes": len(native), "expected_initial": "GDNEXT 64",
            "expected_final": "GDNEXT 128",
            "scope": "read-only exact-layout probe; emulator controls required"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, default=PACKAGE)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--output", type=Path,
                        default=ROOT / ".build/resident-distinct-postgc-candidate-v4/GDNEXT.py")
    args = parser.parse_args()
    print(json.dumps(build(args.output, args.package, args.source), indent=2))
