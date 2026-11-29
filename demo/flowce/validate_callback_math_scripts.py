"""Replay the pinned eight-command CAS corpus through callback File → Run script."""

from __future__ import annotations

import pathlib
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import argparse
import hashlib
import json
import shutil

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT, dump_state
from demo.flowce.probe_main_session import parse_record
from demo.flowce.probe_main_session_archive import records as session_records
from demo.flowce.validate_xip_archive_named import named_records
from demo.flowce.validate_xip_archive_session import SENDER, checked, guest
from demo.flowce.validate_xip_math_scripts import (
    ADVANCED_CASES, APPLICATION_CASES, INTEGER_CASES, STANDARD_CASES,
)
from demo.flowce.validate_xip_on_irq import symbol

NATIVE_SENDER = ROOT.parent / "ti84evo-emu/target/release/send_native.exe"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path,
                        help="evidence_dir from probe_phase3_guest.py --main-fiber")
    parser.add_argument("--group", choices=("standard", "integer", "advanced",
                                             "applications"), default="standard")
    parser.add_argument("--only", help="run one named case from the selected group")
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    callback = json.loads((run / "callback-fiber-summary.json").read_text())
    single = json.loads((run / "callback-script-summary.json").read_text())
    if not (startup.get("callback_fiber_trial") and startup.get("xip_scan_trial")
            and startup.get("owned_work_trial") and startup.get("main1_traced")
            and callback.get("callback_f1_factor_saved_on_quit")
            and single.get("native_do_run_traced")):
        raise RuntimeError("requires validated full callback and File script trials")
    elf = run / "attempt-0.elf"
    archive = int(startup["archive_address"], 16)
    image = (run / "attempt-0.bin").read_bytes()
    data_delta = (int(startup["actual_data_base"], 16) -
                  int(startup["linked_data_base"], 16))
    native_run = symbol(elf, "_Z6do_runPKc") + archive - int(
        startup["linked_address"], 16)

    def data(name: str) -> int:
        return symbol(elf, name) + data_delta

    groups = {"standard": STANDARD_CASES, "integer": INTEGER_CASES,
              "advanced": ADVANCED_CASES, "applications": APPLICATION_CASES}
    cases = [case for case in groups[args.group]
             if args.only is None or case[0] == args.only]
    if not cases:
        parser.error(f"unknown case {args.only!r} in {args.group} group")
    results = {}
    for label, expression, host in cases:
        prefix = "callback-math" if args.group == "standard" else f"callback-math-{args.group}"
        work = run / f"{prefix}-{label}"
        work.mkdir(exist_ok=True)
        source = work / "source.py"
        source.write_bytes(expression.encode("ascii"))
        carrier = work / "FEF9000.8mp2"
        checked([sys.executable, str(ROOT / "tools/pack_flowevo_script.py"),
                 str(source), "--filename", "MATH.py", "--output", str(carrier)],
                work / "pack.log")
        flash = work / "verify.flash"
        shutil.copyfile(run / "before-smartpad.flash", flash)
        sent = work / "script-sent.state"
        checked([str(NATIVE_SENDER), str(BUNDLE), str(flash), str(carrier), str(sent)],
                work / "script-send.log")
        downloaded = [item for item in named_records(flash.read_bytes())
                      if item["id"] == 900]
        if (len(downloaded) != 1 or downloaded[0]["filename"] != "MATH.py" or
                downloaded[0]["generation"] != 1 or
                downloaded[0]["data"] != expression.encode("ascii")):
            raise RuntimeError(f"{label}: guest USB changed the script carrier")
        scanner_sent = work / "scanner-sent.state"
        checked([str(SENDER), str(BUNDLE), str(flash),
                 str(run / "XIPSCAN.py"), "XIPSCAN", str(scanner_sent)],
                work / "scanner-send.log")
        installed = guest(work, "installed", flash, scanner_sent,
                          "on wait=300 right right right down down enter wait=300 enter wait=500",
                          800_000_000)
        launched = guest(work, "splash", flash, installed,
                         "on wait=300 enter wait=300 down down down right right enter wait=500",
                         900_000_000)
        menu = guest(work, "file-menu", flash, launched,
                     "5 wait=300 graph wait=300 down down down down down down enter wait=300",
                     900_000_000)
        browser = guest(work, "browser", flash, menu,
                        "down down down down down enter wait=500", 900_000_000)
        before_flash = work / "before-run.flash"
        shutil.copyfile(flash, before_flash)
        ran = guest(work, "result", flash, browser, "enter wait=500", 900_000_000)

        def word(state: pathlib.Path, state_flash: pathlib.Path,
                 address: int, name: str) -> int:
            raw = dump_state(state, state_flash, address, address + 4,
                             work / f"{name}.bin")
            return int.from_bytes(raw, "little")

        reads_before = word(browser, before_flash, data("evo_named_read_calls"),
                            "reads-before")
        reads_after = word(ran, flash, data("evo_named_read_calls"), "reads-after")
        list_calls = word(browser, before_flash, data("evo_named_list_calls"),
                          "list-calls")
        count = word(ran, flash, data("Last_Line"), "line-count")
        line_base = word(ran, flash, data("Line"), "line-base")
        if not 1 <= count <= 64 or not 0x20000000 <= line_base < 0x20180000:
            raise RuntimeError(f"{label}: invalid guest history {count}, {line_base:#x}")
        row_pointer = word(ran, flash, line_base + 16 * (count - 1), "row-pointer")
        if not 0x20000000 <= row_pointer < 0x20180000:
            raise RuntimeError(f"{label}: result pointer outside guest RAM")
        row_bytes = dump_state(ran, flash, row_pointer, row_pointer + 512,
                               work / "result-row.bin")
        answer = row_bytes.split(b"\0", 1)[0].decode("latin1")
        exact, separator, approximate = host.partition("  ~ ")
        if answer.lower() != exact.lower() or list_calls < 1 or reads_after <= reads_before:
            raise RuntimeError(f"{label}: host {host!r}, guest {answer!r}, "
                               f"reads {reads_before}->{reads_after}")
        guest_approximate = None
        approximate_screen_sha256 = None
        if separator:
            form_flash = work / "form.flash"
            shutil.copyfile(flash, form_flash)
            form_state = guest(work, "form", form_flash, ran,
                               "up wait=200 trace wait=300", 500_000_000)
            form_count = word(form_state, form_flash, data("Last_Line"),
                              "form-line-count")
            form_base = word(form_state, form_flash, data("Line"), "form-line-base")
            if not 1 <= form_count <= 64 or not 0x20000000 <= form_base < 0x20180000:
                raise RuntimeError(f"{label}: invalid decimal history")
            form_pointer = word(form_state, form_flash,
                                form_base + 16 * (form_count - 1),
                                "form-row-pointer")
            form_bytes = dump_state(form_state, form_flash,
                                    form_pointer, form_pointer + 512,
                                    work / "form-result-row.bin")
            guest_approximate = form_bytes.split(b"\0", 1)[0].decode("latin1")
            if guest_approximate != approximate:
                raise RuntimeError(f"{label}: expected decimal {approximate!r}, "
                                   f"got {guest_approximate!r}")
            approximate_screen_sha256 = hashlib.sha256(
                (work / "archive-xip-form.png").read_bytes()).hexdigest()
        if flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
            raise RuntimeError(f"{label}: native XIP image moved during evaluation")
        if label == cases[0][0]:
            trace_flash = work / "trace.flash"
            shutil.copyfile(before_flash, trace_flash)
            trace = checked([str(CLI), "run", str(BUNDLE), "--flash-file",
                             str(trace_flash), "--load-state", str(browser),
                             "--keys", "enter wait=500", "--max-cycles", "900000000",
                             "--trace-range", f"{native_run:08x}..{native_run + 4:08x}"],
                            work / "native-trace.log")
            if f"N {native_run:08x}:" not in trace:
                raise RuntimeError(f"{label}: native do_run was not traced")
        quit_state = guest(work, "quit", flash, ran, "yequ wait=300", 300_000_000)
        marker = word(quit_state, flash, 0x2009c798, "quit-marker")
        slot = word(quit_state, flash, 0x200a75e0, "quit-slot")
        descriptor = word(quit_state, flash, 0x2009b21c, "quit-descriptor")
        if marker != 0x71 or slot != 0x00674390 or descriptor != 0:
            raise RuntimeError(f"{label}: Quit did not restore SmartPad and release RAM")
        retained = [item for item in named_records(flash.read_bytes())
                    if item["id"] == 900]
        sessions = session_records(flash.read_bytes())
        saved_rows = ([row["text"] for row in
                       parse_record(max(sessions, key=lambda item: item["generation"])["bytes"])["rows"]]
                      if sessions else [])
        if (len(retained) != 1 or retained[0]["data"] != expression.encode("ascii") or
                not saved_rows or saved_rows[-1].lower() != exact.lower() or
                flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image):
            raise RuntimeError(f"{label}: script or answer did not persist after Quit")
        result_screen = work / "archive-xip-result.png"
        results[label] = {
            "script": expression, "pinned_host_result": host,
            "guest_result": answer, "pinned_host_approximate":
            approximate if separator else None,
            "guest_approximate": guest_approximate,
            "approximate_screen_sha256": approximate_screen_sha256,
            "native_file_reads": reads_after - reads_before,
            "carrier_sha256": hashlib.sha256(carrier.read_bytes()).hexdigest(),
            "screen_sha256": hashlib.sha256(result_screen.read_bytes()).hexdigest(),
            "session_result_retained": True, "guest_resets": 0,
        }
        print(f"{label}: {answer}", flush=True)
    report = {
        "firmware_version": "7.1.0.4421", "emulator_only": True,
        "guest_usb_delivery": True, "case_group": args.group,
        "case_subset": args.only,
        "native_image_sha256": hashlib.sha256(image).hexdigest(),
        "native_do_run_address": f"0x{native_run:08x}",
        "native_do_run_traced": True,
        "host_comparison_ignores_variable_case": True,
        "cases": results, "all_cases_passed": len(results) == len(cases),
        "physical_hardware": "untested", "evidence_dir": str(run),
    }
    name = ("callback-math-scripts-summary.json" if args.group == "standard" and args.only is None
            else f"callback-math-scripts-{args.group}-summary.json" if args.only is None
            else f"callback-math-scripts-{args.group}-{args.only}.json")
    (run / name).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
