"""Emulator-only USB send check at 67 Archive records with varying script sizes."""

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
from probe_usb_archive_count_guest import ARCHIVE, SIGNED, command, named
from validate_archive_wrap import HOME_SHA256
from validate_raw_combined_three_stage_guest import append


def fixture(source: bytes, source_bytes: int) -> bytes:
    image = bytearray(source)
    rows = entries(image)
    free = rows[-1].data - 44
    for index in range(67 - len(rows)):
        name = named(index)
        for pad in range(4):
            try:
                data, header = encode(name, b"#" + b"A" * source_bytes + b"\n" + b"#" * pad)
                break
            except RuntimeError:
                continue
        else:
            raise RuntimeError("large Python record alignment failed")
        free = append(image, free, data, header)
    result = bytes(image)
    if len(entries(result)) != 67 or result[SIGNED] != source[SIGNED]:
        raise RuntimeError("large-record fixture differs")
    return result


def main() -> None:
    source = SOURCE.read_bytes()
    if hashlib.sha256(source).hexdigest() != SOURCE_SHA256:
        raise RuntimeError("pinned OS 7.1 source changed")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    emulator = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = emulator / "evo-cli.exe", emulator / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="usb-archive-size-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    program = output / "CAPTEST.py"
    program.write_text("print('CAPTEST')\n", encoding="ascii")
    result = {"scope": "host-seeded 67-record Archive source-size USB emulator probe",
              "source_sha256": SOURCE_SHA256, "cases": {}, "hardware": False,
              "output": str(output)}
    for size in (64, 4096, 8192, 16384):
        before = fixture(source, size)
        flash = output / f"bytes-{size}.flash"
        flash.write_bytes(before)
        screen = output / f"bytes-{size}-cold.png"
        cold = [str(cli), "run", str(bundle), "--flash-file", str(flash),
                "--keys", "wait=300", "--max-cycles", "700000000",
                "--save-state", str(output / f"bytes-{size}-cold.state"),
                "--screenshot", str(screen)]
        cold_code, cold_report = command(cold)
        (output / f"bytes-{size}-cold.txt").write_text(cold_report, encoding="utf-8")
        reset = re.search(r"resets: (\d+) ", cold_report)
        if not reset or flash.read_bytes()[ARCHIVE] != before[ARCHIVE]:
            raise RuntimeError(f"size {size}: cold boot changed Archive or omitted reset report")
        cold_hash = hashlib.sha256(screen.read_bytes()).hexdigest()
        send_state = output / f"bytes-{size}-sent.state"
        send_code, send_report = command([str(sender), str(bundle), str(flash),
                                          str(program), program.stem, str(send_state)])
        (output / f"bytes-{size}-send.txt").write_text(send_report, encoding="utf-8")
        if flash.read_bytes()[ARCHIVE] != before[ARCHIVE]:
            raise RuntimeError(f"size {size}: USB send changed Archive")
        case = {"record_count": 67, "source_bytes_per_added_record": size,
                "added_total_data_bytes": sum(row.length for row in entries(before)
                                              if row.name.startswith("CAP")),
                "cold_exit": cold_code, "cold_resets": int(reset.group(1)),
                "cold_screen_sha256": cold_hash,
                "cold_home_hash_matches": cold_hash == HOME_SHA256,
                "send_exit": send_code, "send_bz": 'Remote("BZ")' in send_report,
                "send_state_saved": send_state.is_file(),
                "archive_unchanged": True}
        result["cases"][str(size)] = case
        (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
        print(size, case, flush=True)


if __name__ == "__main__":
    main()
