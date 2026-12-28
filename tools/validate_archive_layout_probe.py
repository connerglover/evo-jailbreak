"""Check the read-only native Archive diagnostic on guest-created layouts.

All transfers and execution use disposable emulator flash. Hardware is not run.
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
from build_archive_layout_probe import build
from probe_prefilled_archive_app import USER_PROGRAMS
from validate_archive_wrap import KEYS, run


SCREEN_HASHES = (
    "ce2d080f860700f02b7a11981d1c6c9d03aaf64ccd4428ced543fdd76b66fbf8",
    "d8f23e1db514fd516cf370f9f1c35f4d641c76bbc9b96125306f30c66eb9fadc",
    "cdc6a6f9a4e4b74f9ec979cb64dd16b6d3bdd34d31811e1a617667e454f7477b",
    "063cd20fd5d966580ed4a67119e44a368f7de3adcce7fe70c63ff5f3b94393b1",
)
OCCUPIED_SCREEN_SHA256 = "4f3c1af96242be0af510532a6a100b5af67a9ba32e87e40b1619c0984f9c254e"
RETIRED_SCREEN_SHA256 = "860152fe8c212391c0fa0c758b9aea02f1095b5ff7863337140b63ca9cbd89cf"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path,
                        default=ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--target", type=Path,
                        default=ROOT.parent / "ti84evo-emu/target/release")
    args = parser.parse_args()
    bundle, target = args.bundle.resolve(), args.target.resolve()
    audit(bundle)
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    for binary in (cli, sender):
        if not binary.is_file():
            parser.error(f"missing emulator tool: {binary}")
    output = Path(tempfile.mkdtemp(prefix="archive-layout-probe-", dir=ROOT / ".build"))
    program = output / "ARCHLAY.py"
    payload_length, payload_digest = build(program)
    if program.read_bytes() != (ROOT / "deliver/ArchiveLayout.py").read_bytes():
        raise RuntimeError("committed ArchiveLayout.py differs from the rebuilt diagnostic")
    working = output / "working.flash"
    run(output / "provision.txt", str(cli), "provision", str(bundle),
        "--flash-file", str(working))
    cursor = 0x00FFFFD4
    results = []
    for count in range(4):
        if count:
            name, contents = USER_PROGRAMS[count - 1]
            source = output / f"{name}.py"
            source.write_bytes(contents)
            before = working.read_bytes()
            run(output / f"{name}-send.txt", str(sender), str(bundle), str(working),
                str(source), name, str(output / f"{name}.state"), "--archive")
            current = working.read_bytes()
            if (current[16 + cursor:16 + cursor + 4] != b"2TE#" or
                    current.count(contents) != 1 or
                    current[16 + cursor + 44:16 + 0x1000000] !=
                    before[16 + cursor + 44:16 + 0x1000000]):
                raise RuntimeError(f"guest did not append {name} at expected Archive header")
            length = struct.unpack_from("<I", current, 16 + cursor + 16)[0]
            cursor -= ((length + 3) & ~3) + 44
        source_bytes = working.read_bytes()
        if source_bytes[16 + cursor:16 + cursor + 4] != b"\xff" * 4:
            raise RuntimeError("next Archive header is not erased in the control flash")
        flash = output / f"layout-{count}.flash"
        shutil.copyfile(working, flash)
        state = output / f"layout-{count}.state"
        run(output / f"layout-{count}-send.txt", str(sender), str(bundle), str(flash),
            str(program), "ARCHLAY", str(state))
        screen = output / f"layout-{count}.png"
        report = run(output / f"layout-{count}-run.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(state),
                     "--keys", KEYS, "--max-cycles", "650000000",
                     "--screenshot", str(screen))
        digest = hashlib.sha256(screen.read_bytes()).hexdigest()
        if ("resets: 0" not in report or "stop: cycle-limit" not in report or
                flash.read_bytes()[16 + 0x680000:16 + 0x1000000] !=
                source_bytes[16 + 0x680000:16 + 0x1000000] or
                flash.read_bytes()[16 + 0x380000:16 + 0x680000] !=
                source_bytes[16 + 0x380000:16 + 0x680000] or
                digest != SCREEN_HASHES[count]):
            raise RuntimeError(f"Archive diagnostic changed flash or output for {count} records")
        results.append({"guest_records": count, "next_header_vma": f"0x{cursor:08x}",
                        "next_header_decimal": cursor, "screenshot_sha256": digest,
                        "archive_unchanged": True})
    occupied = bytearray(working.read_bytes())
    if occupied[16 + cursor - 1] != 0xff:
        raise RuntimeError("occupied-range probe byte is not erased")
    occupied[16 + cursor - 1] = 0xfe
    occupied_flash = output / "occupied-range.flash"
    occupied_flash.write_bytes(occupied)
    occupied_state = output / "occupied-range.state"
    run(output / "occupied-range-send.txt", str(sender), str(bundle), str(occupied_flash),
        str(program), "ARCHLAY", str(occupied_state))
    occupied_screen = output / "occupied-range.png"
    occupied_report = run(output / "occupied-range-run.txt", str(cli), "run", str(bundle),
                          "--flash-file", str(occupied_flash), "--load-state",
                          str(occupied_state), "--keys", KEYS, "--max-cycles", "650000000",
                          "--screenshot", str(occupied_screen))
    occupied_digest = hashlib.sha256(occupied_screen.read_bytes()).hexdigest()
    if ("resets: 0" not in occupied_report or
            occupied_flash.read_bytes()[16 + 0x680000:16 + 0x1000000] !=
            occupied[16 + 0x680000:16 + 0x1000000] or
            occupied_flash.read_bytes()[16 + 0x380000:16 + 0x680000] !=
            occupied[16 + 0x380000:16 + 0x680000] or
            occupied_digest != OCCUPIED_SCREEN_SHA256):
        raise RuntimeError("occupied-range diagnostic changed Archive or output")
    retired_flash = output / "retired-record.flash"
    shutil.copyfile(working, retired_flash)
    before_delete = retired_flash.read_bytes()
    run(output / "retired-delete.txt", str(sender), str(bundle), str(retired_flash),
        "UNUSED", "USERNEXT", str(output / "retired-delete.state"), "--delete-python")
    after_delete = retired_flash.read_bytes()
    changed = [address for address in range(0x680000, 0x1000000)
               if before_delete[16 + address] != after_delete[16 + address]]
    if (len(changed) != 1 or before_delete[16 + changed[0]] != 0xff or
            after_delete[16 + changed[0]] != 0):
        raise RuntimeError("guest deletion did not retire exactly one Archive header")
    retired_state = output / "retired-record.state"
    run(output / "retired-send.txt", str(sender), str(bundle), str(retired_flash),
        str(program), "ARCHLAY", str(retired_state))
    retired_screen = output / "retired-record.png"
    retired_report = run(output / "retired-run.txt", str(cli), "run", str(bundle),
                         "--flash-file", str(retired_flash), "--load-state", str(retired_state),
                         "--keys", KEYS, "--max-cycles", "650000000",
                         "--screenshot", str(retired_screen))
    retired_digest = hashlib.sha256(retired_screen.read_bytes()).hexdigest()
    if ("resets: 0" not in retired_report or
            retired_flash.read_bytes()[16 + 0x680000:16 + 0x1000000] !=
            after_delete[16 + 0x680000:16 + 0x1000000] or
            retired_digest != RETIRED_SCREEN_SHA256):
        raise RuntimeError("retired-record diagnostic changed Archive or output")
    summary = {"payload_bytes": payload_length, "payload_sha256": payload_digest,
               "cases": results, "occupied_range_screenshot_sha256": occupied_digest,
               "retired_record_status_vma": f"0x{changed[0]:08x}",
               "retired_record_screenshot_sha256": retired_digest,
               "evidence_dir": str(output),
               "scope": "read-only native guest diagnostic on four guest layouts, a host-mutated occupied range, and one guest-deleted record; no hardware"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
