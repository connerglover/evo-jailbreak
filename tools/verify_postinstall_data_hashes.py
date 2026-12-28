"""Compare physical 14-record EVHAA with saved user exports and delivered Apps."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
from pathlib import Path

from build_stage0_status import expected_holder, fnv
from decode_archive_data_hashes import decode
from verify_hardware_data_hashes import expected_smartpad_hashes


BOOT_STAGE_SHA256 = "0ed2ec6c1edf6e5a9201f15d57db807c98122e71f5ce0f1aa2f790f487450796"
BOOT_CONTENT_SHA256 = "d7c93acf8ed03f799480afde24caca5cf018b52f24b91430806ef5f9675c0331"


def boot_data(path: Path) -> bytes:
    source = path.read_bytes()
    if hashlib.sha256(source).hexdigest() != BOOT_STAGE_SHA256:
        raise ValueError("delivered boot stage changed")
    matches = []
    for node in ast.walk(ast.parse(source.decode("utf-8"))):
        if (isinstance(node, ast.Assign) and
                any(isinstance(target, ast.Name) and target.id == "payload"
                    for target in node.targets) and
                isinstance(node.value, ast.Call) and
                isinstance(node.value.func, ast.Name) and
                node.value.func.id == "bytearray" and
                len(node.value.args) == 1 and
                isinstance(node.value.args[0], ast.Constant) and
                isinstance(node.value.args[0].value, bytes)):
            matches.append(node.value.args[0].value)
    if len(matches) != 1:
        raise ValueError("boot stage native bytes not found")
    contents = matches[0][-556:]
    if hashlib.sha256(contents).hexdigest() != BOOT_CONTENT_SHA256:
        raise ValueError("boot stage Archive bytes changed")
    return contents[:512]


def verify(list_path: Path, expected_fnv: int, inventory_path: Path,
           exports_path: Path, smartpad_flash: Path, boot_stage: Path) -> dict:
    decoded = decode(list_path, 14, expected_fnv)
    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    exports = json.loads(exports_path.read_text(encoding="utf-8"))
    if (decoded["next_header_vma"] != "0x00fc24e8" or
            inventory["record_count"] != 12 or
            inventory["next_header_vma"] != "0x00fc3740" or
            exports["inventory_fnv1a32"] != inventory["inventory_fnv1a32"] or
            not exports["export_checksums_and_metadata_match_inventory"] or
            [item["record_index"] for item in exports["exports"]] != list(range(10))):
        raise ValueError("physical inventory or exports do not match staged layout")
    names = [item["name"] for item in exports["exports"]]
    expected = [item["payload_fnv1a32"] for item in exports["exports"]]
    names += ["SmartPad APPIMG", "SmartPad BOOTMARK", "EvoColor EVCAPP", "EvoColor BOOTEVCA"]
    expected += expected_smartpad_hashes(smartpad_flash, inventory["records"])
    expected += [f"0x{fnv(expected_holder()[8:]):08x}",
                 f"0x{fnv(boot_data(boot_stage)[8:]):08x}"]
    actual = decoded["record_payload_fnv1a32"]
    mismatches = [i for i, (got, want) in enumerate(zip(actual, expected)) if got != want]
    if mismatches:
        raise ValueError(f"post-install Archive payload mismatches at indices {mismatches}")
    return {"record_count": 14,
            "next_header_vma": decoded["next_header_vma"],
            "data_hash_list_fnv1a32": decoded["list_fnv1a32"],
            "data_hash_file_sha256": decoded["source"]["file_sha256"],
            "all_ten_saved_user_records_match_current_flash_payloads": True,
            "both_smartpad_and_both_evocolor_records_match_delivered_payloads": True,
            "records": [{"index": i, "name": name, "payload_fnv1a32": actual[i]}
                        for i, name in enumerate(names)],
            "scope": "owner-run read-only physical payload hash probe; compares FNV-1a hashes, not a full flash dump"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("list_file", type=Path)
    parser.add_argument("--expected-fnv", type=lambda text: int(text, 0), required=True)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--exports", type=Path, required=True)
    parser.add_argument("--smartpad-flash", type=Path, required=True)
    parser.add_argument("--boot-stage", type=Path, default=Path(__file__).resolve().parents[1] /
                        "deliver/EVCOL2.py")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = verify(args.list_file.resolve(), args.expected_fnv,
                    args.inventory.resolve(), args.exports.resolve(),
                    args.smartpad_flash.resolve(), args.boot_stage.resolve())
    encoded = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.write_text(encoded, encoding="utf-8")
    print(encoded)


if __name__ == "__main__":
    main()
