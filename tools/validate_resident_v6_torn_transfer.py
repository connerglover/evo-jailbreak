"""Cancel v6 guest USB transfers before Kermit finish on disposable flash.

The emulator-only sender stops after acknowledged data bytes and drops USB
without Z/B. A physical cable pull or RAM exhaustion is not modeled here.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import shutil

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from run_resident_bundle_usb import ORDER, check_package, wrapper_file
from validate_resident_v6_wrapper_resume import (
    ARCHIVE_AND_SIGNED, CANONICAL, PACKAGE, SOURCE, assert_prefix, cold_boot,
    digest, send,
)
from validate_archive_wrap import run


SOURCE_SHA256 = "a99b5bfb0c9bc8fe219666deac7c0805aceb5dbc34892ca184aa28a6ccb52f98"
CASES = (("EVSC", 2, 900), ("EVCKPA", 4, 64))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--canonical", type=Path, default=CANONICAL)
    parser.add_argument("--package", type=Path, default=PACKAGE)
    parser.add_argument("--output", type=Path,
                        default=ROOT / ".build/resident-v6-torn-transfer")
    args = parser.parse_args()
    package = args.package.resolve()
    manifest, _ = check_package(package)
    original = args.source.read_bytes()
    canonical = args.canonical.read_bytes()
    if (digest(original) != SOURCE_SHA256 or
            digest(canonical) != manifest["guest_fixture_sha256"] or
            manifest["transfer_order"] != ORDER or
            any(e.name in ORDER for e in entries(original))):
        raise RuntimeError("v6 source, canonical fixture, or wrapper package changed")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    torn_sender = ROOT / "target/release/emu_torn_native_transfer.exe"
    if not torn_sender.is_file():
        raise RuntimeError("build with cargo build --release --bin emu_torn_native_transfer")
    audit(bundle)
    output = args.output.resolve()
    if output.exists():
        raise RuntimeError(f"evidence directory already exists: {output}")
    output.mkdir(parents=True)
    results = {}
    for name, prefix, threshold in CASES:
        case = output / name
        case.mkdir()
        flash = case / "working.flash"
        shutil.copyfile(args.source, flash)
        for index, item in enumerate(manifest["records"][:prefix], 1):
            send(case, flash, item, package, sender, bundle, f"setup-{index}")
        before = flash.read_bytes()
        assert_prefix(before, manifest, prefix, original)
        target = manifest["records"][prefix]
        if target["name"] != name:
            raise RuntimeError(f"{name}: transfer order changed")
        report = run(case / "cancel.txt", str(torn_sender), str(bundle),
                     str(flash), str(wrapper_file(package, target["wrapper"])),
                     str(case / "cancelled.state"), str(threshold))
        stopped = re.fullmatch(
            rf"cancelled {name} after (\d+) of (\d+) data bytes\s*", report)
        if stopped is None:
            raise RuntimeError(f"{name}: cancellation report differs")
        acknowledged, total = map(int, stopped.groups())
        if (acknowledged < threshold or acknowledged > total or
                (name == "EVSC" and acknowledged == total) or
                (name == "EVCKPA" and acknowledged != total)):
            raise RuntimeError(f"{name}: cancellation occurred at the wrong boundary")
        torn = flash.read_bytes()
        if torn[ARCHIVE_AND_SIGNED] != before[ARCHIVE_AND_SIGNED]:
            raise RuntimeError(f"{name}: canceled transfer changed Archive or signed images")
        assert_prefix(torn, manifest, prefix, original)
        cold_boot(case, flash, cli, bundle, "after-cancel")
        if flash.read_bytes()[ARCHIVE_AND_SIGNED] != before[ARCHIVE_AND_SIGNED]:
            raise RuntimeError(f"{name}: cold boot changed canceled transfer flash")
        for index, item in enumerate(manifest["records"][prefix:], prefix + 1):
            send(case, flash, item, package, sender, bundle, f"retry-{index}")
            assert_prefix(flash.read_bytes(), manifest, index, original)
        cold_boot(case, flash, cli, bundle, "completed")
        completed = flash.read_bytes()
        if completed[ARCHIVE_AND_SIGNED] != canonical[ARCHIVE_AND_SIGNED]:
            raise RuntimeError(f"{name}: retry differs from canonical final image")
        results[name] = {"acknowledged_data_bytes": acknowledged,
                         "total_data_bytes": total,
                         "kermit_finish_sent": False,
                         "canceled_transfer_left_archive_and_signed_unchanged": True,
                         "cold_home_resets": 0,
                         "retry_matches_canonical": True}
        print(f"{name}: canceled transfer and retry passed", flush=True)
    summary = {"cases": results, "evidence_dir": str(output),
               "scope": "disposable emulator USB callback cancellation only"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
