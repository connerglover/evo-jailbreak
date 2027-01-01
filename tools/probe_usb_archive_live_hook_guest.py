"""Emulator-only USB send with 67 records and a callable first-Home E hook.

The hook returns 85 and never writes flash. All records are host-seeded into a
disposable copy. This isolates Archive/USB behavior from installer staging.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from probe_launcher_capacity import read_ram
from probe_usb_archive_count_guest import ARCHIVE, SIGNED, command, fixture
from validate_archive_wrap import HOME_SHA256
from validate_first_home_raw_three_guest import MARKER, names_for, seeded_source
from validate_raw_combined_three_stage_guest import append, carrier


def main() -> None:
    source = SOURCE.read_bytes()
    if hashlib.sha256(source).hexdigest() != SOURCE_SHA256:
        raise RuntimeError("pinned OS 7.1 source changed")
    output = Path(tempfile.mkdtemp(prefix="usb-archive-livehook-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    # Thumb: movs r0,#85; bx lr. The E wrapper records this return in MARKER.
    seeded, _, _, _ = seeded_source(output / "seed", source,
                                    controller=bytes.fromhex("55207047"), stages=3)
    image = bytearray(seeded)
    free = entries(image)[-1].data - 44
    for name in names_for(41):
        data, header, _ = carrier(name, b"\xff" * 3000)
        free = append(image, free, data, header)
    # A small unique record brings the total from 66 to 67.
    extra = fixture(source, 24)
    row = entries(extra)[-1]
    data = extra[16 + row.data:16 + row.header]
    header = extra[16 + row.header:16 + row.header + 44]
    append(image, free, data, header)
    before = bytes(image)
    if len(entries(before)) != 67 or before[SIGNED] != source[SIGNED]:
        raise RuntimeError("67-record active-E fixture differs")
    flash = output / "working.flash"
    flash.write_bytes(before)
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    emulator = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = emulator / "evo-cli.exe", emulator / "evo-jailbreak.exe"
    audit(bundle)
    state = output / "cold.state"
    screen = output / "cold.png"
    cold_code, cold_report = command([str(cli), "run", str(bundle),
                                      "--flash-file", str(flash), "--keys", "wait=300",
                                      "--max-cycles", "700000000",
                                      "--save-state", str(state),
                                      "--screenshot", str(screen)])
    (output / "cold.txt").write_text(cold_report, encoding="utf-8")
    resets = re.search(r"resets: (\d+) ", cold_report)
    if not resets or flash.read_bytes()[ARCHIVE] != before[ARCHIVE]:
        raise RuntimeError("active-E cold boot changed Archive")
    marker = read_ram(cli, bundle, flash, state, {"marker": (MARKER, 4)})
    marker_value = int.from_bytes(marker["marker"], "little")
    dismiss_state = output / "dismiss.state"
    dismiss_screen = output / "dismiss.png"
    dismiss_code, dismiss_report = command([str(cli), "run", str(bundle),
                                            "--flash-file", str(flash),
                                            "--load-state", str(state),
                                            "--keys", "enter wait=300",
                                            "--max-cycles", "500000000",
                                            "--save-state", str(dismiss_state),
                                            "--screenshot", str(dismiss_screen)])
    (output / "dismiss.txt").write_text(dismiss_report, encoding="utf-8")
    if dismiss_code or flash.read_bytes()[ARCHIVE] != before[ARCHIVE]:
        raise RuntimeError("RAM Cleared dismissal failed or changed Archive")
    dismissed_marker = read_ram(cli, bundle, flash, dismiss_state,
                                {"marker": (MARKER, 4)})
    dismissed_marker_value = int.from_bytes(dismissed_marker["marker"], "little")
    program = output / "CAPTEST.py"
    program.write_text("print('CAPTEST')\n", encoding="ascii")
    sent_state = output / "sent.state"
    send_code, send_report = command([str(sender), str(bundle), str(flash),
                                      str(program), program.stem, str(sent_state)])
    (output / "send.txt").write_text(send_report, encoding="utf-8")
    if flash.read_bytes()[ARCHIVE] != before[ARCHIVE]:
        raise RuntimeError("active-E USB send changed Archive")
    digest = hashlib.sha256(screen.read_bytes()).hexdigest()
    result = {"scope": "host-seeded 67-record callable first-Home E USB control",
              "source_sha256": SOURCE_SHA256, "record_count": 67,
              "cold_exit": cold_code, "cold_resets": int(resets.group(1)),
              "cold_screen_sha256": digest, "cold_home_hash_matches": digest == HOME_SHA256,
              "callback_marker_cold": marker_value,
              "dismiss_exit": dismiss_code,
              "dismiss_screen_sha256": hashlib.sha256(dismiss_screen.read_bytes()).hexdigest(),
              "callback_marker_dismissed": dismissed_marker_value,
              "send_exit": send_code, "send_bz": 'Remote("BZ")' in send_report,
              "send_state_saved": sent_state.is_file(), "archive_unchanged": True,
              "hardware": False, "output": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2), flush=True)


if __name__ == "__main__":
    main()
