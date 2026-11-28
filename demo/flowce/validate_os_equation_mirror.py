"""Check opt-in EQY Archive recovery after an OS Y variable disappears."""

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
import tempfile

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from demo.flowce.audit_main_memory import BUNDLE, ROOT, dump_state
import cbor2
from demo.flowce.probe_os_equation import guest as boot_guest
from demo.flowce.validate_xip_archive_named import named_records
from demo.flowce.validate_xip_archive_session import SENDER, checked, guest

RAM_START, RAM_END = 0x200f0000, 0x20145000
CASES = {
    1: ("os-equation-export-sin.flash", "0300c25811", "sin(x)=>y1", "sin(x)"),
    9: ("os-equation-export-new-y9.flash", "010039", "9=>y9", "9"),
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path,
                        help="opt-in mirror build after equation export validation")
    parser.add_argument("--slot", type=int, choices=CASES, default=1)
    parser.add_argument("--replace-with-cos", action="store_true",
                        help="change live OS Y1 through guest USB before cold boot")
    args = parser.parse_args()
    if args.replace_with_cos and args.slot != 1:
        parser.error("--replace-with-cos applies only to Y1")
    run = args.run_dir.resolve()
    source_name, record_hex, expected_edit, expected_result = CASES[args.slot]
    ce_record = bytes.fromhex(record_hex)
    archive_name = f"EQY{args.slot}"
    startup = json.loads((run / "startup-summary.json").read_text())
    if not (startup.get("xip_scan_trial") and startup.get("owned_work_trial")):
        raise RuntimeError("requires an OS-owned XIP scanner guest build")
    source_flash = run / source_name
    records = [r for r in named_records(source_flash.read_bytes())
               if r["filename"] == archive_name]
    if len(records) != 1 or records[0]["data"] != ce_record:
        raise RuntimeError(f"FlowEVO did not mirror {archive_name}: {records}")
    out = pathlib.Path(tempfile.mkdtemp(prefix="os-equation-mirror-",
                                        dir=ROOT / ".build/flowce"))
    if args.replace_with_cos:
        replaced = out / "replaced.flash"
        shutil.copyfile(source_flash, replaced)
        send = checked([str(ROOT / "target/release/send_os_equation.exe"),
                        str(replaced),
                        str(ROOT / "demo/flowce/evidence/flowevo-os-equation-cos.cbor"),
                        str(out / "replaced.state"), "0",
                        str(run / "archive-xip-os-equation-export-sin-quit.state")],
                       out / "replace.log")
        replacement = out / "replaced.cbor"
        readback = checked([str(ROOT / "target/release/export_os_equation.exe"),
                            str(replaced), str(out / "replaced.state"),
                            str(replacement), str(out / "replaced-usb.state"), "Y1"],
                           out / "replace-usb.log")
        if ("guest resets=0" not in send or "guest resets=0" not in readback or
                cbor2.loads(replacement.read_bytes()).get("data") !=
                bytes.fromhex("41e417e811e40000") or
                [r["data"] for r in named_records(replaced.read_bytes())
                 if r["filename"] == "EQY1"] != [ce_record]):
            raise RuntimeError("live OS cosine replacement changed the private mirror")
        source_flash = replaced
    flash = out / "cold.flash"
    shutil.copyfile(source_flash, flash)
    cold = boot_guest(out, "cold-home", flash, None, None, 1_250_000_000)
    exporter = ROOT / "target/release/export_os_equation.exe"
    absent = subprocess.run([str(exporter), str(flash), str(cold),
                             str(out / "cold-y.cbor"), str(out / "cold-usb.state"),
                             f"Y{args.slot}"],
                            cwd=ROOT, capture_output=True, text=True)
    (out / "cold-usb.log").write_text(absent.stdout + absent.stderr)
    if absent.returncode == 0 or 'Remote("NF")' not in absent.stderr:
        raise RuntimeError(f"cold boot retained unexpected OS Y{args.slot}: {absent.stderr}")
    sent = out / "sent.state"
    checked([str(SENDER), str(BUNDLE), str(flash), str(run / "XIPSCAN.py"),
             "XIPSCAN", str(sent)], out / "send.log")
    installed = guest(out, "installed", flash, sent,
                      "on wait=300 right right right down down enter wait=300 enter wait=500",
                      800_000_000)
    splash = guest(out, "splash", flash, installed,
                   "on wait=300 enter wait=300 down down down right right enter wait=500",
                   900_000_000)
    console = guest(out, "console", flash, splash, "5 wait=300", 600_000_000)
    empty = guest(out, "empty-editor", flash, console,
                  "clear wait=150", 250_000_000)
    menu = guest(out, "menu", flash, empty,
                 "graph " + "down " * 6 + "enter wait=300", 650_000_000)
    prompt = guest(out, "prompt", flash, menu,
                   "down " * 7 + "enter wait=300", 750_000_000)
    imported = guest(out, "imported", flash, prompt,
                     f"{args.slot} wait=500", 650_000_000)

    nm = subprocess.run(["arm-none-eabi-nm", str(run / "attempt-0.elf")],
                        cwd=ROOT, check=True, capture_output=True, text=True).stdout
    linked = int(startup["linked_data_base"], 16)
    actual = int(startup["actual_data_base"], 16)

    def address(name: str) -> int:
        match = re.search(rf"^([0-9a-f]+) [A-Za-z] {re.escape(name)}$", nm, re.M)
        if not match:
            raise RuntimeError(f"missing native symbol: {name}")
        return actual + int(match[1], 16) - linked

    ram = dump_state(imported, flash, RAM_START, RAM_END, out / "imported-ram.bin")

    def word(name: str) -> int:
        return struct.unpack_from("<I", ram, address(name) - RAM_START)[0]

    edit_pointer = word("_ZL9Edit_Line")
    if not RAM_START <= edit_pointer < RAM_END - 100:
        raise RuntimeError("imported editor pointer outside owned RAM")
    text = ram[edit_pointer - RAM_START:edit_pointer - RAM_START + 100]
    edit = text.split(b"\0", 1)[0].decode("latin1")
    if (edit != expected_edit or word("evo_os_equation_read_hits") != 0 or
            word("evo_os_equation_mirror_hits") != 0 or
            word("evo_os_equation_mirror_failures") != 0):
        raise RuntimeError(f"Archive fallback did not restore Y{args.slot}: {edit!r}")
    evaluated = guest(out, "evaluated", flash, imported,
                      "enter wait=500", 650_000_000)
    result_ram = dump_state(evaluated, flash, RAM_START, RAM_END,
                            out / "evaluated-ram.bin")
    count = struct.unpack_from("<I", result_ram,
                               address("Last_Line") - RAM_START)[0]
    line_base = struct.unpack_from("<I", result_ram,
                                   address("Line") - RAM_START)[0]
    if not 2 <= count <= 100 or not RAM_START <= line_base < RAM_END - count * 16:
        raise RuntimeError("evaluated history pointers invalid")
    history = []
    for index in (count - 2, count - 1):
        pointer = struct.unpack_from("<I", result_ram,
                                     line_base + 16 * index - RAM_START)[0]
        if not RAM_START <= pointer < RAM_END - 100:
            raise RuntimeError("evaluated line pointer outside owned RAM")
        raw = result_ram[pointer - RAM_START:pointer - RAM_START + 100]
        history.append(raw.split(b"\0", 1)[0].decode("latin1"))
    if history != [expected_edit, expected_result]:
        raise RuntimeError(f"recovered equation did not evaluate: {history}")
    report = {
        "firmware_version": "7.1.0.4421",
        "emulator_only": True,
        "physical_hardware_tested": False,
        "mirror_name": archive_name,
        "mirror_generation": records[0]["generation"],
        "mirror_data_hex": ce_record.hex(),
        "preboot_live_os_equation": ("cos(X)" if args.replace_with_cos else
                                       "sin(X)" if args.slot == 1 else "9"),
        "fresh_boot_os_equation": "NF",
        "reinstalled_from_archived_image": True,
        "original_file_menu_import": edit,
        "evaluated_history_tail": history,
        "native_os_read_hits_after_boot": 0,
        "import_screen_sha256": hashlib.sha256(
            (out / "archive-xip-imported.png").read_bytes()).hexdigest(),
        "guest_reset_count": 0,
    }
    suffix = ("-stale" if args.replace_with_cos else
              "" if args.slot == 1 else f"-y{args.slot}")
    evidence = ROOT / f"demo/flowce/evidence/flowevo-os-equation-mirror{suffix}.json"
    evidence.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"work_dir: {out}")


if __name__ == "__main__":
    main()
