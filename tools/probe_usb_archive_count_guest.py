"""Disposable emulator control for USB send across Archive record counts.

The source is the pinned OS 7.1 guest fixture. Extra tiny Python records are
host-seeded only in copied flash images; no calculator is accessed.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

from archive_checkpoint_scan import entries
from archive_python_record import encode
from audit_launcher_registry import ROOT, audit
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from validate_archive_wrap import HOME_SHA256
from validate_raw_combined_three_stage_guest import append


ARCHIVE = slice(16 + 0x680000, 16 + 0x1000000)
SIGNED = slice(16 + 0x380000, 16 + 0x680000)


def named(index: int) -> str:
    return "CAP" + chr(65 + index // 26) + chr(65 + index % 26)


def fixture(source: bytes, count: int) -> bytes:
    image = bytearray(source)
    rows = entries(image)
    if len(rows) > count:
        raise ValueError("requested count is below source count")
    free = rows[-1].data - 44
    for index in range(count - len(rows)):
        name = named(index)
        for padding in range(4):
            try:
                data, header = encode(name, b"# USB count control\n" + b"#" * padding)
                break
            except RuntimeError:
                continue
        else:
            raise RuntimeError("record alignment failed")
        free = append(image, free, data, header)
    result = bytes(image)
    if len(entries(result)) != count or result[SIGNED] != source[SIGNED]:
        raise RuntimeError("host fixture changed signed data or record count")
    return result


def command(args: list[str]) -> tuple[int, str]:
    done = subprocess.run(args, cwd=ROOT, capture_output=True, text=True,
                          timeout=90, check=False)
    return done.returncode, done.stdout + done.stderr


def main() -> None:
    source = SOURCE.read_bytes()
    if hashlib.sha256(source).hexdigest() != SOURCE_SHA256:
        raise RuntimeError("pinned OS 7.1 source changed")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    emulator = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = emulator / "evo-cli.exe", emulator / "evo-jailbreak.exe"
    audit(bundle)
    if not cli.is_file() or not sender.is_file():
        raise RuntimeError("emulator CLI or sender missing")
    output = Path(tempfile.mkdtemp(prefix="usb-archive-count-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    program = output / "CAPTEST.py"
    program.write_text("print('CAPTEST')\n", encoding="ascii")
    cases = {}
    for count in (23, 60, 65, 66, 67, 68):
        before = fixture(source, count)
        flash = output / f"count-{count}.flash"
        flash.write_bytes(before)
        cold_state = output / f"count-{count}-cold.state"
        cold_screen = output / f"count-{count}-cold.png"
        code, report = command([str(cli), "run", str(bundle), "--flash-file",
                                str(flash), "--keys", "wait=300", "--max-cycles",
                                "700000000", "--save-state", str(cold_state),
                                "--screenshot", str(cold_screen)])
        (output / f"count-{count}-cold.txt").write_text(report, encoding="utf-8")
        cold_resets = re.search(r"resets: (\d+) ", report)
        if not cold_resets or flash.read_bytes()[ARCHIVE] != before[ARCHIVE]:
            raise RuntimeError(f"count {count}: cold boot did not preserve Archive")
        cold_hash = hashlib.sha256(cold_screen.read_bytes()).hexdigest()
        state = output / f"count-{count}-sent.state"
        code_send, sent = command([str(sender), str(bundle), str(flash),
                                   str(program), program.stem, str(state)])
        (output / f"count-{count}-send.txt").write_text(sent, encoding="utf-8")
        if flash.read_bytes()[ARCHIVE] != before[ARCHIVE]:
            raise RuntimeError(f"count {count}: USB send changed Archive")
        cases[str(count)] = {"cold_exit": code,
                             "cold_resets": int(cold_resets.group(1)),
                             "cold_screen_sha256": cold_hash,
                             "cold_home_hash_matches": cold_hash == HOME_SHA256,
                             "send_exit": code_send,
                             "send_bz": 'Remote("BZ")' in sent,
                             "send_state_saved": state.is_file(),
                             "archive_unchanged": True}
        print(count, cases[str(count)], flush=True)
    result = {"scope": "host-seeded tiny-record Archive count/USB send emulator probe",
              "source_sha256": SOURCE_SHA256, "cases": cases,
              "hardware": False, "output": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2), flush=True)


if __name__ == "__main__":
    main()
