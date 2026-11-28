"""Run a guest-USB script through the full FlowEVO callback File menu."""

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
from demo.flowce.validate_xip_on_irq import symbol

NATIVE_SENDER = ROOT.parent / "ti84evo-emu/target/release/send_native.exe"
SCREEN_SHA256 = "4bddca2be8e2635c438796259d83e3f5ab276d3c35cfc6cbf6a0d26e85c6f0d1"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path,
                        help="evidence_dir from probe_phase3_guest.py --main-fiber")
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    callback = json.loads((run / "callback-fiber-summary.json").read_text())
    if not (startup.get("callback_fiber_trial") and startup.get("xip_scan_trial")
            and startup.get("owned_work_trial") and startup.get("main1_traced")
            and callback.get("callback_f1_factor_saved_on_quit")):
        raise RuntimeError("requires a validated full callback-fiber image")

    source = run / "callback-script-source.py"
    source.write_bytes(b"2+3")
    carrier = run / "callback-script-FEF9000.8mp2"
    checked([sys.executable, str(ROOT / "tools/pack_flowevo_script.py"),
             str(source), "--filename", "SAMPLE.py", "--output", str(carrier)],
            run / "callback-script-pack.log")
    flash = run / "callback-script-verify.flash"
    shutil.copyfile(run / "before-smartpad.flash", flash)
    sent = run / "callback-script-module-sent.state"
    checked([str(NATIVE_SENDER), str(BUNDLE), str(flash), str(carrier), str(sent)],
            run / "callback-script-module-send.log")
    scripts = [item for item in named_records(flash.read_bytes())
               if item["id"] == 900]
    if (len(scripts) != 1 or scripts[0]["filename"] != "SAMPLE.py" or
            scripts[0]["generation"] != 1 or scripts[0]["data"] != b"2+3"):
        raise RuntimeError("guest USB did not retain the exact downloaded script")
    scanner_sent = run / "callback-script-scanner-sent.state"
    checked([str(SENDER), str(BUNDLE), str(flash), str(run / "XIPSCAN.py"),
             "XIPSCAN", str(scanner_sent)],
            run / "callback-script-scanner-send.log")
    installed = guest(run, "cb-script-installed", flash, scanner_sent,
                      "on wait=300 right right right down down enter wait=300 enter wait=500",
                      800_000_000)
    launched = guest(run, "cb-script-splash", flash, installed,
                     "on wait=300 enter wait=300 down down down right right enter wait=500",
                     900_000_000)
    menu = guest(run, "cb-script-file-menu", flash, launched,
                 "5 wait=300 graph wait=300 down down down down down down enter wait=300",
                 900_000_000)
    browser = guest(run, "cb-script-browser", flash, menu,
                    "down down down down down enter wait=500", 900_000_000)
    browser_flash = run / "callback-script-before-run.flash"
    shutil.copyfile(flash, browser_flash)
    ran = guest(run, "cb-script-result", flash, browser,
                "enter wait=500", 900_000_000)

    elf = run / "attempt-0.elf"
    data_delta = (int(startup["actual_data_base"], 16) -
                  int(startup["linked_data_base"], 16))

    def data(name: str) -> int:
        return symbol(elf, name) + data_delta

    def counter(state: pathlib.Path, state_flash: pathlib.Path,
                name: str, label: str) -> int:
        address = data(name)
        raw = dump_state(state, state_flash, address, address + 4,
                         run / f"callback-script-{label}-{name}.bin")
        return int.from_bytes(raw, "little")

    reads_before = counter(browser, browser_flash, "evo_named_read_calls", "before")
    reads_after = counter(ran, flash, "evo_named_read_calls", "after")
    list_calls = counter(browser, browser_flash, "evo_named_list_calls", "browser")
    last_id = counter(ran, flash, "evo_named_last_id", "after")
    generation = counter(ran, flash, "evo_named_last_generation", "after")
    line_count = counter(ran, flash, "Last_Line", "result")
    line_array = counter(ran, flash, "Line", "result")
    if line_count != 1 or not 0x20000000 <= line_array < 0x20180000:
        raise RuntimeError(f"invalid callback script history: {line_count}")
    row_pointer = int.from_bytes(dump_state(
        ran, flash, line_array, line_array + 4,
        run / "callback-script-result-pointer.bin"), "little")
    if not 0x20000000 <= row_pointer < 0x20180000:
        raise RuntimeError("callback script row pointer is outside guest RAM")
    row_bytes = dump_state(ran, flash, row_pointer, row_pointer + 64,
                           run / "callback-script-result-row.bin")
    rows = [row_bytes.split(b"\0", 1)[0].decode("latin1")]
    if (list_calls < 1 or reads_after <= reads_before or rows != ["5"]):
        raise RuntimeError(f"callback File menu did not run SAMPLE.py: "
                           f"list={list_calls}, reads={reads_before}->{reads_after}, "
                           f"id={last_id}, generation={generation}, rows={rows}")
    result_screen = run / "archive-xip-cb-script-result.png"
    screen_hash = hashlib.sha256(result_screen.read_bytes()).hexdigest()
    if screen_hash != SCREEN_SHA256:
        raise RuntimeError(f"callback script result screen changed: {screen_hash}")

    archive = int(startup["archive_address"], 16)
    image = (run / "attempt-0.bin").read_bytes()
    if flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
        raise RuntimeError("script execution changed the native XIP image")
    actual_run = symbol(elf, "_Z6do_runPKc") + archive - int(
        startup["linked_address"], 16)
    trace_flash = run / "callback-script-trace.flash"
    shutil.copyfile(browser_flash, trace_flash)
    trace = checked([str(CLI), "run", str(BUNDLE), "--flash-file", str(trace_flash),
                     "--load-state", str(browser), "--keys", "enter wait=500",
                     "--max-cycles", "900000000", "--trace-range",
                     f"{actual_run:08x}..{actual_run + 4:08x}"],
                    run / "callback-script-native-trace.log")
    if f"N {actual_run:08x}:" not in trace:
        raise RuntimeError("native FlowCE do_run instruction was not traced")

    quit_state = guest(run, "cb-script-quit", flash, ran,
                       "yequ wait=300", 300_000_000)
    marker = int.from_bytes(dump_state(quit_state, flash, 0x2009c798,
                                       0x2009c79c,
                                       run / "callback-script-quit-marker.bin"), "little")
    slot = int.from_bytes(dump_state(quit_state, flash, 0x200a75e0,
                                     0x200a75e4,
                                     run / "callback-script-quit-slot.bin"), "little")
    descriptor = int.from_bytes(dump_state(quit_state, flash, 0x2009b21c,
                                           0x2009b220,
                                           run / "callback-script-quit-arena.bin"), "little")
    if marker != 0x71 or slot != 0x00674390 or descriptor != 0:
        raise RuntimeError("callback script Quit did not save and restore SmartPad")
    retained = [item for item in named_records(flash.read_bytes())
                if item["id"] == 900]
    if len(retained) != 1 or retained[0]["data"] != b"2+3":
        raise RuntimeError("downloaded script changed after native execution")
    sessions = session_records(flash.read_bytes())
    session_rows = ([row["text"] for row in
                     parse_record(sessions[0]["bytes"])["rows"]]
                    if len(sessions) == 1 else [])
    save_failures = counter(quit_state, flash,
                            "evo_archive_save_failures", "quit")
    if (session_rows != ["5"] or save_failures != 0 or
            flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image):
        raise RuntimeError("script result was not retained in Archive after Quit")
    result = {
        "firmware_version": "7.1.0.4421", "emulator_only": True,
        "guest_usb_delivery": True, "downloaded_file": "SAMPLE.py",
        "downloaded_script": "2+3", "archive_record_crc_valid": True,
        "file_browser_list_calls": list_calls,
        "native_file_reads": reads_after - reads_before,
        "last_file_id_after_autosave": last_id,
        "last_file_generation_after_autosave": generation,
        "native_do_run_address": f"0x{actual_run:08x}",
        "native_do_run_traced": True, "result_history": rows,
        "result_screen_sha256": screen_hash,
        "normal_quit_returned": True,
        "script_result_retained_after_quit": True,
        "session_rows_after_quit": session_rows,
        "original_smartpad_slot_restored": True,
        "os_allocation_released": True, "guest_resets_each_step": 0,
        "physical_hardware": "untested", "evidence_dir": str(run),
    }
    (run / "callback-script-summary.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
