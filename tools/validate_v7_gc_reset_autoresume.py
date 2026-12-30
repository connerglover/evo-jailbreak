"""Resume a guest-installed v7 package after GC and the final USB transfer.

The source is a disposable emulator flash with GCFIXD and the first four v7
records already installed and compacted by the OS. This never opens COM4.
"""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_resident_v7 import digest, verify as verify_build
from probe_launcher_capacity import read_ram
from validate_archive_chain import host_chain
from validate_archive_wrap import run
from validate_resident_gated_order import record_bytes, reset_ram
from validate_resident_stage_gc import active_hashes
from validate_resident_v7_wrappers import ORDER, PERSISTENT, SIGNED, check_apps


SOURCE = ROOT / ".build/resident-gc-final-gc-s2nba_kl/working.flash"
REFERENCE = ROOT / ".build/resident-v7-wrappers-zttau9r0/working.flash"
BUILD = ROOT / ".build/resident-v7-source-a"


def active(image: bytes, name: str):
    return [entry for entry in entries(image)
            if entry.name == name and entry.status == 255]


def preserved(image: bytes, omitted: set[str]) -> Counter[str]:
    result: Counter[str] = Counter()
    for entry in entries(image):
        if entry.status == 255 and entry.name not in omitted:
            result[hashlib.sha256(record_bytes(image, entry)).hexdigest()] += 1
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--reference", type=Path, default=REFERENCE)
    parser.add_argument("--build-dir", type=Path, default=BUILD)
    args = parser.parse_args()

    build = args.build_dir.resolve()
    verify_build(build)
    index = json.loads((build / "v7-index.json").read_text(encoding="utf-8"))
    manifest = json.loads((build / "wrappers/manifest.json").read_text(
        encoding="utf-8"))
    if tuple(manifest["transfer_order"]) != ORDER:
        raise RuntimeError("v7 transfer order changed")
    listed = {item["name"]: item for item in manifest["records"]}
    if set(listed) != set(ORDER):
        raise RuntimeError("v7 package record set changed")

    source = args.source.read_bytes()
    reference = args.reference.read_bytes()
    old = active(source, "GCFIXD")
    completed = active(reference, "GCFIXC")
    if (len(old) != 1 or old[0].length != 12288 or
            digest(source[16 + old[0].data:16 + old[0].header]) !=
            index["target_data_sha256"] or
            len(completed) != 1 or completed[0].length != 6144 or
            source[SIGNED] != reference[SIGNED] or
            active(source, "EVSA") or active(source, "GCFIXC")):
        raise RuntimeError("compacted pre-final or completed reference differs")
    expected_c = record_bytes(reference, completed[0])
    for name in ORDER[:-1]:
        have, expected = active(source, name), active(reference, name)
        if (len(have) != 1 or len(expected) != 1 or
                record_bytes(source, have[0]) != record_bytes(reference, expected[0])):
            raise RuntimeError(f"compacted {name} differs from completed package")

    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="v7-gc-reset-autoresume-",
                                   dir=ROOT / ".build"))
    flash = output / "working.flash"
    flash.write_bytes(source)
    before_hashes = active_hashes(source)
    free = host_chain(source)[2]
    if source[16 + free - 6144:16 + free + 44] != b"\xff" * 6188:
        raise RuntimeError("post-GC final staging target is occupied")

    package = listed["EVSA"]
    wrapper = Path(package["wrapper"])
    if digest(wrapper.read_bytes()) != package["wrapper_sha256"]:
        raise RuntimeError("final wrapper differs from v7 package manifest")
    sent = output / "send-EVSA.state"
    run(output / "send-EVSA.txt", str(sender), str(bundle), str(flash),
        str(wrapper), "EVSA", str(sent), "--native-file")
    transferred = flash.read_bytes()
    final_module, expected_module = active(transferred, "EVSA"), active(reference, "EVSA")
    if (len(final_module) != 1 or len(expected_module) != 1 or
            record_bytes(transferred, final_module[0]) !=
            record_bytes(reference, expected_module[0]) or
            preserved(transferred, {"EVSA"}) != before_hashes or
            transferred[SIGNED] != source[SIGNED] or
            active(transferred, "GCFIXC")):
        raise RuntimeError("guest final transfer changed existing Archive or signed images")

    after, home = reset_ram(output, "after-gc-final", flash, sent, bundle, cli)
    ram = read_ram(cli, bundle, flash, home,
                   {"marker": (0x2014065c, 4),
                    "checkpoint": (0x20140658, 4)})
    marker = int.from_bytes(ram["marker"], "little")
    checkpoint = int.from_bytes(ram["checkpoint"], "little")
    new = active(after, "GCFIXC")
    retired = [entry for entry in entries(after) if entry.name == "GCFIXD"]
    if (marker != 0x55 or checkpoint != 0x02002e0f or
            len(new) != 1 or record_bytes(after, new[0]) != expected_c or
            len(retired) != 1 or retired[0].status != 0 or
            preserved(after, {"GCFIXC"}) !=
            preserved(transferred, {"GCFIXD"}) or
            after[SIGNED] != source[SIGNED]):
        raise RuntimeError("post-GC Reset RAM did not safely complete GCFIXC")
    check_apps(output, "after-gc-final", flash, home, bundle, cli)

    result = {
        "source_active_records": sum(before_hashes.values()),
        "garbage_collected_before_final_transfer": True,
        "final_wrapper_sha256": digest(wrapper.read_bytes()),
        "callback_marker": f"0x{marker:02x}",
        "checkpoint_tag": f"0x{checkpoint:08x}",
        "completed_GCFIXC_matches_independent_v7_trial": True,
        "prior_active_records_and_signed_images_preserved": True,
        "reset_home_and_apps_list_passed": True,
        "source_sha256": digest(source),
        "final_sha256": digest(after),
        "scope": "guest USB transfer and OS Reset RAM in disposable emulator only",
        "evidence_dir": str(output),
    }
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
