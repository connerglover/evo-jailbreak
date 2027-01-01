"""Emulator USB send control with one duplicate archived Python name."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from probe_usb_archive_count_guest import ARCHIVE, SIGNED, command, fixture
from validate_archive_wrap import HOME_SHA256
from validate_first_home_raw_three_guest import names_for
from validate_raw_combined_three_stage_guest import append, carrier


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--unique-control", action="store_true")
    args = parser.parse_args()
    source = SOURCE.read_bytes()
    if hashlib.sha256(source).hexdigest() != SOURCE_SHA256:
        raise RuntimeError("pinned OS 7.1 source changed")
    label = "unique" if args.unique_control else "duplicate"
    output = Path(tempfile.mkdtemp(prefix=f"usb-archive-{label}-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    image = bytearray(source)
    free = entries(image)[-1].data - 44
    names = list(names_for(41))
    if not args.unique_control:
        names[1] = names[0]
    for name in names:
        data, header, _ = carrier(name, b"\xff" * 3000)
        free = append(image, free, data, header)
    # Match the unique-name carrier control's 67-record count.
    extra = fixture(source, 26)
    for row in entries(extra)[23:]:
        data = extra[16 + row.data:16 + row.header]
        header = extra[16 + row.header:16 + row.header + 44]
        free = append(image, free, data, header)
    before = bytes(image)
    records = entries(before)
    expected = 1 if args.unique_control else 2
    if (len(records) != 67 or len([r for r in records if r.name == names[0]]) != expected
            or before[SIGNED] != source[SIGNED]):
        raise RuntimeError(f"67-record {label}-name fixture differs")
    flash = output / "working.flash"
    flash.write_bytes(before)
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    emulator = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = emulator / "evo-cli.exe", emulator / "evo-jailbreak.exe"
    audit(bundle)
    screen = output / "cold.png"
    cold_code, cold_report = command([str(cli), "run", str(bundle),
                                      "--flash-file", str(flash), "--keys", "wait=300",
                                      "--max-cycles", "700000000",
                                      "--save-state", str(output / "cold.state"),
                                      "--screenshot", str(screen)])
    (output / "cold.txt").write_text(cold_report, encoding="utf-8")
    resets = re.search(r"resets: (\d+) ", cold_report)
    if not resets or flash.read_bytes()[ARCHIVE] != before[ARCHIVE]:
        raise RuntimeError("duplicate-name cold boot changed Archive")
    program = output / "CAPTEST.py"
    program.write_text("print('CAPTEST')\n", encoding="ascii")
    sent_state = output / "sent.state"
    send_code, send_report = command([str(sender), str(bundle), str(flash),
                                      str(program), program.stem, str(sent_state)])
    (output / "send.txt").write_text(send_report, encoding="utf-8")
    if flash.read_bytes()[ARCHIVE] != before[ARCHIVE]:
        raise RuntimeError("duplicate-name USB send changed Archive")
    digest = hashlib.sha256(screen.read_bytes()).hexdigest()
    result = {"scope": f"host-seeded 67-record {label} Python-name USB control",
              "source_sha256": SOURCE_SHA256, "record_count": 67,
              "duplicate_name": None if args.unique_control else names[0],
              "cold_exit": cold_code, "cold_resets": int(resets.group(1)),
              "cold_screen_sha256": digest, "cold_home_hash_matches": digest == HOME_SHA256,
              "send_exit": send_code, "send_bz": 'Remote("BZ")' in send_report,
              "send_state_saved": sent_state.is_file(), "archive_unchanged": True,
              "hardware": False, "output": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2), flush=True)


if __name__ == "__main__":
    main()
