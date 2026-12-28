"""Compare a physical 16-record EVHAA export with saved Archive hashes."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
from pathlib import Path

from audit_launcher_registry import ROOT
from build_icon_status import expected_holder
from build_stage0_status import fnv
from decode_archive_data_hashes import decode


PRIOR = ROOT / ".build/hardware-archive-export-2026-12-28/postinstall-data-verification.json"
MANIFEST = ROOT / "deliver/IconUpgrade14.json"


def boot_data(manifest: dict) -> bytes:
    stage = next(stage for stage in manifest["stages"] if stage["index"] == 5)
    if (stage["target_vma"] != "0x00fc12bc" or stage["bytes"] != 556 or
            stage["label"] != "boot-record"):
        raise ValueError("icon boot stage layout changed")
    source = (ROOT / stage["program"]).read_bytes()
    if hashlib.sha256(source).hexdigest() != stage["program_sha256"]:
        raise ValueError("delivered icon boot stage changed")
    matches = []
    for node in ast.walk(ast.parse(source.decode("utf-8"))):
        if (isinstance(node, ast.Assign) and
                any(isinstance(target, ast.Name) and target.id == "payload"
                    for target in node.targets) and
                isinstance(node.value, ast.Call) and
                isinstance(node.value.func, ast.Name) and node.value.func.id == "bytearray" and
                len(node.value.args) == 1 and
                isinstance(node.value.args[0], ast.Constant) and
                isinstance(node.value.args[0].value, bytes)):
            matches.append(node.value.args[0].value)
    if len(matches) != 1:
        raise ValueError("icon boot stage native bytes not found")
    contents = matches[0][-556:]
    if hashlib.sha256(contents).hexdigest() != stage["content_sha256"]:
        raise ValueError("icon boot content changed")
    return contents[:512]


def verify(list_file: Path, expected_fnv: int, prior_file: Path = PRIOR) -> dict:
    decoded = decode(list_file, 16, expected_fnv)
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    prior = json.loads(prior_file.read_text(encoding="utf-8"))
    if (decoded["next_header_vma"] != "0x00fc1290" or
            manifest["diagnostic_line"] != "ARCHIVE 42 0 14 16524520" or
            manifest["stacked_icon_upgrade"] is not True or
            manifest["image"]["signature_tlv_present"] is not False or
            prior["record_count"] != 14 or
            prior["next_header_vma"] != "0x00fc24e8" or
            not prior["all_ten_saved_user_records_match_current_flash_payloads"] or
            not prior["both_smartpad_and_both_evocolor_records_match_delivered_payloads"]):
        raise ValueError("prior hardware evidence or new layout is not the pinned state")
    names = [item["name"] for item in prior["records"]]
    expected = [item["payload_fnv1a32"] for item in prior["records"]]
    names += ["EvoColor ICOAPP", "EvoColor BOOTICON"]
    expected += [f"0x{fnv(expected_holder()[8:]):08x}",
                 f"0x{fnv(boot_data(manifest)[8:]):08x}"]
    actual = decoded["record_payload_fnv1a32"]
    mismatches = [i for i, (got, want) in enumerate(zip(actual, expected)) if got != want]
    if mismatches:
        raise ValueError(f"icon upgrade Archive payload mismatches at indices {mismatches}")
    return {"record_count": 16,
            "next_header_vma": decoded["next_header_vma"],
            "data_hash_list_fnv1a32": decoded["list_fnv1a32"],
            "data_hash_file_sha256": decoded["source"]["file_sha256"],
            "all_fourteen_prior_payload_hashes_unchanged": True,
            "new_holder_and_boot_payloads_match_delivered_bytes": True,
            "records": [{"index": i, "name": name, "payload_fnv1a32": actual[i]}
                        for i, name in enumerate(names)],
            "scope": "owner-run read-only Archive payload hashes; not a full flash dump"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("list_file", type=Path)
    parser.add_argument("--expected-fnv", type=lambda text: int(text, 0), required=True)
    parser.add_argument("--prior", type=Path, default=PRIOR)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = verify(args.list_file.resolve(), args.expected_fnv, args.prior.resolve())
    encoded = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.write_text(encoded, encoding="utf-8")
    print(encoded)


if __name__ == "__main__":
    main()
