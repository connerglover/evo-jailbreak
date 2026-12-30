"""Check exact-prefix Archive append resume and occupied-byte refusal."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from evo_sdk import build as build_project
from probe_evop_runner import boot, launch
from validate_archive_wrap import run
from validate_evop_archive_append import EXPECTED, assert_records


SOURCE_FLASH = ROOT / ".build/resident-gc-final-gc-h93hjir2/working.flash"
ARCHIVE = slice(16 + 0x680000, 16 + 0x1000000)
SIGNED = slice(16 + 0x380000, 16 + 0x680000)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed-flash", type=Path, default=SOURCE_FLASH)
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-archive-resume-", dir=ROOT / ".build"))
    project = output / "project"
    shutil.copytree(ROOT / "sdk/examples/archive_append_project", project)
    build_project(project, linked=True)
    baseline_flash = output / "baseline.flash"
    shutil.copyfile(args.installed_flash, baseline_flash)
    run(output / "send.txt", str(sender), str(bundle), str(baseline_flash),
        str(project / "build/WRSAPI.py"), "WRSAPI",
        str(output / "sent.state"), "--archive")
    baseline = baseline_flash.read_bytes()
    chain = entries(baseline)
    if not chain:
        raise RuntimeError("source fixture has no Archive records")
    free = chain[-1].data - 44
    first_data, first_header = EXPECTED["EVSAVA"]
    second_data, _ = EXPECTED["EVSAVB"]
    data_at = free - len(first_data)
    second_header_at = data_at - 44
    second_data_at = second_header_at - len(second_data)
    if baseline[16 + second_data_at:16 + free + 44] != \
            b"\xff" * (free + 44 - second_data_at):
        raise RuntimeError("target is not fully erased before staging")
    variants = {
        "data_prefix": ((data_at, first_data[:16]), True),
        "data_full": ((data_at, first_data), True),
        "tail_prefix": ((data_at, first_data),
                        (free + 4, first_header[4:24]), True),
        "tail_full": ((data_at, first_data),
                      (free + 4, first_header[4:]), True),
        "out_of_order_tail": ((data_at, first_data[:16]),
                              (free + 4, first_header[4:8]), False),
        "occupied_data": ((data_at + 8, b"\x7a"), False),
        "nonprefix_data": ((data_at + 8, first_data[8:12]), False),
        "occupied_tail": ((free + 8, b"\x7a"), False),
    }
    result = {}
    for label, variant in variants.items():
        should_append = variant[-1]
        flash = output / f"{label}.flash"
        prepared = bytearray(baseline)
        for address, value in variant[:-1]:
            prepared[16 + address:16 + address + len(value)] = value
        flash.write_bytes(prepared)
        home = boot(output, f"{label}-home", cli, bundle, flash)
        opened = launch(output, f"{label}-open", cli, bundle, flash, home,
                        "down down down down enter wait=300")
        after = flash.read_bytes()
        expected_color = (0, 255, 0) if should_append else (255, 0, 0)
        if opened.getpixel((100, 100)) != expected_color or after[SIGNED] != baseline[SIGNED]:
            raise RuntimeError(f"{label}: wrong result or signed image change")
        if should_append:
            assert_records(after)
            changed = {at for at in range(0x680000, 0x1000000)
                       if prepared[16 + at] != after[16 + at]}
            if not changed or any(not second_data_at <= at < free + 44 for at in changed):
                raise RuntimeError(f"{label}: write escaped the two target records")
        elif after[ARCHIVE] != prepared[ARCHIVE]:
            raise RuntimeError(f"{label}: occupied target was modified")
        result[label] = {"accepted": should_append,
                         "archive_bytes_changed_by_guest": sum(
                             a != b for a, b in zip(prepared[ARCHIVE], after[ARCHIVE]))}
    summary = {"free_header": f"0x{free:08x}", "cases": result,
               "scope": "host-prepared partial states on disposable emulator flash",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
