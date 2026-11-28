"""Exercise FlowCE's Y1 export and import through the Evo guest and Archive."""

from __future__ import annotations

import argparse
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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not (startup.get("xip_scan_trial") and startup.get("owned_work_trial") and
            startup.get("direct_poll")):
        raise RuntimeError("requires an OS-owned direct-keypad XIP guest run")
    flash = run / "equation-verify.flash"
    image = (run / "attempt-0.bin").read_bytes()
    archive = int(startup["archive_address"], 16)
    shutil.copyfile(run / "main-direct-third.flash", flash)
    before = named_records(flash.read_bytes())
    if any(record["filename"] == "EQY1" for record in before):
        raise RuntimeError("Y1 already exists before export trial")

    nm = subprocess.run(["arm-none-eabi-nm", str(run / "attempt-0.elf")],
                        cwd=ROOT, check=True, capture_output=True, text=True).stdout
    data_base = int(startup["linked_data_base"], 16)
    actual_data = int(startup["actual_data_base"], 16)
    symbols = {}
    for name in ("evo_named_save_calls", "evo_named_read_calls",
                 "evo_named_last_id", "evo_named_last_generation",
                 "evo_named_save_failures", "evo_diagnostic_file_reads",
                 "evo_diagnostic_file_writes"):
        match = re.search(rf"^([0-9a-f]+) [A-Za-z] {name}$", nm, re.M)
        if not match:
            raise RuntimeError(f"missing native symbol {name}")
        symbols[name] = actual_data + int(match[1], 16) - data_base

    def counters(state: pathlib.Path, label: str) -> dict[str, int]:
        out = {}
        for name, address in symbols.items():
            raw = dump_state(state, flash, address, address + 4,
                             run / f"equation-{label}-{name}.bin")
            out[name] = struct.unpack("<I", raw)[0]
        return out

    initial = counters(run / "main-direct-third.state", "initial")
    # STO inserts FlowCE's `=>`; ALPHA + Evo 1 yields y, then 1 names Y1.
    exported = guest(run, "equation-export", flash, run / "main-direct-third.state",
                     "1 sto alpha 1 1 enter wait=500", 850_000_000)
    export_counts = counters(exported, "export")
    records = named_records(flash.read_bytes())
    y1 = [record for record in records if record["filename"] == "EQY1"]
    if (len(y1) != 1 or y1[0]["data"] != b"\x01\x00\x31" or
            export_counts["evo_named_save_calls"] != initial["evo_named_save_calls"] + 1 or
            export_counts["evo_named_save_failures"] != 0):
        raise RuntimeError(f"FlowCE Y1 export did not reach Archive: {export_counts}, "
                           f"records={[(r['filename'], len(r['data'])) for r in records]}")

    # Main F1 menu's seventh entry opens File. The Y0-Y9 import is source
    # entry 11, displayed eighth because this build omits three editor items.
    file_menu = guest(run, "equation-file-menu", flash, exported,
                      "graph " + "down " * 6 + "enter wait=300", 650_000_000)
    menu = guest(run, "equation-import-menu", flash, file_menu,
                 "down " * 7 + "enter wait=300", 750_000_000)
    edit_match = re.search(r"^([0-9a-f]+) [A-Za-z] _ZL9Edit_Line$", nm, re.M)
    if not edit_match:
        raise RuntimeError("missing upstream edit line symbol")
    edit_at = actual_data + int(edit_match[1], 16) - data_base
    ram_start, ram_end = 0x200f0000, 0x20145000

    def read_edit(state: pathlib.Path, label: str) -> str:
        ram = dump_state(state, flash, ram_start, ram_end,
                         run / f"equation-{label}-ram.bin")
        pointer = struct.unpack_from("<I", ram, edit_at - ram_start)[0]
        return (ram[pointer - ram_start:pointer - ram_start + 100]
                .split(b"\0", 1)[0].decode("latin1")
                if ram_start <= pointer < ram_end else "")

    imported = guest(run, "equation-import", flash, menu,
                     "1 wait=500", 650_000_000)
    import_counts = counters(imported, "import")
    edit_text = read_edit(imported, "import")
    if (import_counts["evo_named_read_calls"] <= export_counts["evo_named_read_calls"] or
            import_counts["evo_named_last_id"] != y1[0]["id"] or
            import_counts["evo_named_last_generation"] != y1[0]["generation"] or
            edit_text != "1=>y1"):
        raise RuntimeError(f"Y1 import did not read the Archive record: "
                           f"{import_counts}, edit={edit_text!r}")

    fresh_flash = run / "equation-fresh.flash"
    shutil.copyfile(flash, fresh_flash)
    flash = fresh_flash
    sent = run / "equation-fresh-sent.state"
    checked([str(SENDER), str(BUNDLE), str(flash), str(run / "XIPSCAN.py"),
             "XIPSCAN", str(sent)], run / "equation-fresh-send.log")
    installed = guest(run, "equation-fresh-installed", flash, sent,
                      "on wait=300 right right right down down enter wait=300 enter wait=500",
                      800_000_000)
    launched = guest(run, "equation-fresh-launched", flash, installed,
                     "on wait=300 enter wait=300 down down down right right enter wait=500",
                     900_000_000)
    fresh_file_menu = guest(run, "equation-fresh-file-menu", flash, launched,
                            "graph " + "down " * 6 + "enter wait=300", 650_000_000)
    fresh_prompt = guest(run, "equation-fresh-import-menu", flash, fresh_file_menu,
                         "down " * 7 + "enter wait=300", 750_000_000)
    fresh_import = guest(run, "equation-fresh-import", flash, fresh_prompt,
                         "1 wait=500", 650_000_000)
    fresh_counts = counters(fresh_import, "fresh-import")
    fresh_edit = read_edit(fresh_import, "fresh-import")
    if (fresh_counts["evo_named_read_calls"] != 1 or fresh_edit != "1=>y1" or
            not any(r["filename"] == "EQY1" and r["data"] == y1[0]["data"]
                    for r in named_records(flash.read_bytes())) or
            flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image):
        raise RuntimeError(f"fresh boot did not import Y1: {fresh_counts}, {fresh_edit!r}")

    report = {"diagnostic_only": True, "os_version": "7.1.0.4421",
              "image_bytes": startup["image_bytes"],
              "equation": "Y1", "archive_record": "EQY1",
              "record_generation": y1[0]["generation"],
              "token_bytes": len(y1[0]["data"]),
              "native_counters_before": initial,
              "native_counters_after_export": export_counts,
              "native_counters_after_import": import_counts,
              "imported_edit_text": edit_text,
              "fresh_boot_native_counters": fresh_counts,
              "fresh_boot_edit_text": fresh_edit,
              "executable_unchanged": True,
              "hardware_ready": False}
    (run / "equation-summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
