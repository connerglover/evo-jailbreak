"""Send a FlowEVO script through guest USB and run it from the File menu."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import shutil
import struct
import subprocess
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from demo.flowce.audit_main_memory import BUNDLE, ROOT, dump_state
from demo.flowce.validate_xip_archive_named import named_records
from demo.flowce.validate_xip_archive_session import SENDER, checked, guest

NATIVE_SENDER = ROOT.parent / "ti84evo-emu/target/release/send_native.exe"
RAM_START, RAM_END = 0x200f0000, 0x20145000
COUNTERS = ("evo_named_read_calls", "evo_named_list_calls",
            "evo_named_last_id", "evo_named_last_generation")
EXPECTED_RESULT_SCREEN = "5248497572f4632cf1b263a1f85bfbe69eb8cd6fe6b8599a81dca5d8ecf54fe1"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not all(startup.get(key) for key in ("xip_scan_trial", "owned_work_trial",
                                                "xip_reloc_trial")):
        raise RuntimeError("requires OS-owned XIP scanner guest run")
    image = (run / "attempt-0.bin").read_bytes()
    archive = int(startup["archive_address"], 16)
    source = run / "script-source.py"
    source.write_bytes(b"2+3")
    carrier = run / "FEF9000.8mp2"
    checked([sys.executable, str(ROOT / "tools/pack_flowevo_script.py"),
             str(source), "--filename", "SAMPLE.py", "--output", str(carrier)],
            run / "script-pack.log")
    flash = run / "script-verify.flash"
    shutil.copyfile(run / "main-direct-third.flash", flash)
    sent = run / "script-module-sent.state"
    checked([str(NATIVE_SENDER), str(BUNDLE), str(flash), str(carrier), str(sent)],
            run / "script-module-send.log")
    records = named_records(flash.read_bytes())
    if (len(records) != 1 or records[0]["filename"] != "SAMPLE.py" or
            records[0]["id"] != 900 or records[0]["generation"] != 1 or
            records[0]["data"] != b"2+3"):
        raise RuntimeError("guest USB did not install the CRC-valid script carrier")
    scanner_sent = run / "script-scanner-sent.state"
    checked([str(SENDER), str(BUNDLE), str(flash), str(run / "XIPSCAN.py"),
             "XIPSCAN", str(scanner_sent)], run / "script-scanner-send.log")
    installed = guest(run, "script-installed", flash, scanner_sent,
                      "on wait=300 right right right down down enter wait=300 enter wait=500",
                      800_000_000)
    launched = guest(run, "script-smartpad", flash, installed,
                     "on wait=300 enter wait=300 down down down right right enter wait=500",
                     900_000_000)
    menu = guest(run, "script-menu", flash, launched,
                 "graph wait=300 down down down down down down enter wait=300",
                 700_000_000)
    browser = guest(run, "script-browser", flash, menu,
                    "down down down down down enter wait=500", 900_000_000)
    ran = guest(run, "script-ran", flash, browser,
                "enter wait=500", 900_000_000)
    nm = subprocess.run(["arm-none-eabi-nm", str(run / "attempt-0.elf")],
                        cwd=ROOT, check=True, capture_output=True, text=True).stdout
    actual_data = int(startup["actual_data_base"], 16)
    linked_data = int(startup["linked_data_base"], 16)
    symbols = {}
    for name in COUNTERS:
        match = re.search(rf"^([0-9a-f]+) [A-Za-z] {name}$", nm, re.M)
        if not match:
            raise RuntimeError(f"missing linked counter {name}")
        symbols[name] = actual_data + int(match[1], 16) - linked_data

    def counters(label: str, state: pathlib.Path) -> dict[str, int]:
        ram = dump_state(state, flash, RAM_START, RAM_END,
                         run / f"script-{label}-ram.bin")
        return {name: struct.unpack_from("<I", ram, address - RAM_START)[0]
                for name, address in symbols.items()}

    before = counters("browser", browser)
    after = counters("ran", ran)
    if (before["evo_named_list_calls"] < 1 or
            after["evo_named_read_calls"] <= before["evo_named_read_calls"] or
            after["evo_named_last_id"] != 900 or
            after["evo_named_last_generation"] != 1):
        raise RuntimeError(f"original File menu did not read and run script: {before}, {after}")
    if flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
        raise RuntimeError("script send changed the XIP executable")
    screenshots = {label: run / f"archive-xip-{label}.png"
                   for label in ("script-browser", "script-ran")}
    if any(not path.is_file() for path in screenshots.values()):
        raise RuntimeError("missing guest File menu screenshots")
    result_digest = hashlib.sha256(screenshots["script-ran"].read_bytes()).hexdigest()
    if result_digest != EXPECTED_RESULT_SCREEN:
        raise RuntimeError("script result screen differs from pinned 2+3 = 5 fixture")
    save_menu = guest(run, "script-save-menu", flash, ran,
                      "graph wait=300 enter wait=300",
                      700_000_000)
    guest(run, "script-saved-session", flash, save_menu,
          "down enter wait=300 3 wait=300 enter wait=300", 900_000_000)
    combined = named_records(flash.read_bytes())
    if sorted((item["filename"], item["id"]) for item in combined) != [
            ("3.xw", 0), ("SAMPLE.py", 900)]:
        raise RuntimeError("downloaded script ID displaced the native saved-file range")
    report = {"diagnostic_only": True, "os_version": "7.1.0.4421",
              "file": "SAMPLE.py", "file_id": 900, "script": "2+3",
              "archive_record_crc_valid": True, "guest_usb_transfer": True,
              "original_file_menu_listed": before["evo_named_list_calls"] >= 1,
              "guest_run_read": after["evo_named_read_calls"] - before["evo_named_read_calls"],
              "before": before, "after": after,
              "browser_screenshot_sha256": hashlib.sha256(
                  screenshots["script-browser"].read_bytes()).hexdigest(),
              "result_screenshot_sha256": result_digest,
              "result_screen_matches_pinned_five": True,
              "new_session_after_import_id": 0,
              "xip_image_unchanged": True, "hardware_ready": False}
    (run / "script-archive-summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
