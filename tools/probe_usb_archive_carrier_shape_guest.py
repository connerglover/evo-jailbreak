"""Emulator-only USB control for 41 raw-carrier-shaped Python records."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import tempfile

from archive_checkpoint_scan import entries
from archive_python_record import encode
from audit_launcher_registry import ROOT, audit
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from probe_usb_archive_count_guest import ARCHIVE, SIGNED, command
from validate_archive_wrap import HOME_SHA256
from validate_first_home_raw_three_guest import names_for
from validate_raw_combined_three_stage_guest import append, carrier


def main() -> None:
    source = SOURCE.read_bytes()
    if hashlib.sha256(source).hexdigest() != SOURCE_SHA256:
        raise RuntimeError("pinned OS 7.1 source changed")
    image = bytearray(source)
    free = entries(image)[-1].data - 44
    for name in names_for(41):
        data, header, _ = carrier(name, b"\xff" * 3000)
        free = append(image, free, data, header)
    for index in range(3):
        name = f"CAP{chr(ord('A') + index)}"
        for pad in range(4):
            try:
                data, header = encode(name, b"# filler\n" + b"#" * pad)
                break
            except RuntimeError:
                continue
        else:
            raise RuntimeError("filler alignment failed")
        free = append(image, free, data, header)
    before = bytes(image)
    if len(entries(before)) != 67 or before[SIGNED] != source[SIGNED]:
        raise RuntimeError("41 carrier-shaped fixture record count differs")
    output = Path(tempfile.mkdtemp(prefix="usb-archive-shape-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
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
    reset = re.search(r"resets: (\d+) ", cold_report)
    if not reset or flash.read_bytes()[ARCHIVE] != before[ARCHIVE]:
        raise RuntimeError("carrier-shaped cold boot changed Archive")
    program = output / "CAPTEST.py"
    program.write_text("print('CAPTEST')\n", encoding="ascii")
    send_state = output / "sent.state"
    send_code, send_report = command([str(sender), str(bundle), str(flash),
                                      str(program), program.stem, str(send_state)])
    (output / "send.txt").write_text(send_report, encoding="utf-8")
    if flash.read_bytes()[ARCHIVE] != before[ARCHIVE]:
        raise RuntimeError("carrier-shaped send changed Archive")
    digest = hashlib.sha256(screen.read_bytes()).hexdigest()
    result = {"scope": "host-seeded 41 carrier-shaped plus 3 filler USB emulator control",
              "record_count": 67, "carrier_count": 41,
              "cold_exit": cold_code, "cold_resets": int(reset.group(1)),
              "cold_screen_sha256": digest, "cold_home_hash_matches": digest == HOME_SHA256,
              "send_exit": send_code, "send_bz": 'Remote("BZ")' in send_report,
              "send_state_saved": send_state.is_file(),
              "archive_unchanged": True, "hardware": False,
              "output": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2), flush=True)


if __name__ == "__main__":
    main()
