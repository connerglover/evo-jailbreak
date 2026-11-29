"""Replay LF, CRLF, and malformed scripts through the full callback image."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT, dump_state
from demo.flowce.probe_main_session import parse_record
from demo.flowce.probe_main_session_archive import records as session_records
from demo.flowce.validate_xip_archive_named import named_records
from demo.flowce.validate_xip_archive_session import SENDER, checked, guest
from demo.flowce.validate_xip_on_irq import symbol

NATIVE_SENDER = ROOT.parent / "ti84evo-emu/target/release/send_native.exe"
SCRIPT = b"a:=2;\nb:=3;\na+b"
CASES = (
    ("lf", SCRIPT, "2, 3, 5"),
    ("crlf", SCRIPT.replace(b"\n", b"\r\n"), "2, 3, 5"),
    ("missing-separators", b"a:=2\nb:=3\na+b", "Bad Argument Type"),
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    callback = json.loads((run / "callback-fiber-summary.json").read_text())
    if not (startup.get("callback_fiber_trial") and startup.get("xip_scan_trial")
            and callback.get("callback_f1_factor_saved_on_quit")):
        raise RuntimeError("requires a validated full callback image")
    elf = run / "attempt-0.elf"
    archive = int(startup["archive_address"], 16)
    image = (run / "attempt-0.bin").read_bytes()
    data_delta = (int(startup["actual_data_base"], 16) -
                  int(startup["linked_data_base"], 16))
    native_run = symbol(elf, "_Z6do_runPKc") + archive - int(
        startup["linked_address"], 16)

    def data(name: str) -> int:
        return symbol(elf, name) + data_delta

    def word(work: pathlib.Path, state: pathlib.Path, flash: pathlib.Path,
             address: int, label: str) -> int:
        raw = dump_state(state, flash, address, address + 4,
                         work / f"{label}.bin")
        return int.from_bytes(raw, "little")

    def history(work: pathlib.Path, state: pathlib.Path,
                flash: pathlib.Path, label: str) -> list[str]:
        count = word(work, state, flash, data("Last_Line"), f"{label}-count")
        array = word(work, state, flash, data("Line"), f"{label}-array")
        if not 1 <= count <= 64 or not 0x20000000 <= array < 0x20180000:
            raise RuntimeError(f"invalid FlowEVO history: {count}, {array:#x}")
        lines = []
        for index in range(max(0, count - 2), count):
            pointer = word(work, state, flash, array + 16 * index,
                           f"{label}-pointer-{index}")
            if not 0x20000000 <= pointer < 0x20180000:
                raise RuntimeError(f"invalid FlowEVO row pointer: {pointer:#x}")
            raw = dump_state(state, flash, pointer, pointer + 512,
                             work / f"{label}-line-{index}.bin")
            lines.append(raw.split(b"\0", 1)[0].decode("utf-8", "replace"))
        return lines

    results = {}
    for label, script, expected in CASES:
        work = run / f"callback-multiline-{label}"
        work.mkdir(exist_ok=True)
        source = work / "source.py"
        source.write_bytes(script)
        carrier = work / "FEF9000.8mp2"
        checked([sys.executable, str(ROOT / "tools/pack_flowevo_script.py"),
                 str(source), "--filename", "MULTI.py", "--output", str(carrier)],
                work / "pack.log")
        flash = work / "verify.flash"
        shutil.copyfile(run / "before-smartpad.flash", flash)
        sent = work / "script-sent.state"
        checked([str(NATIVE_SENDER), str(BUNDLE), str(flash), str(carrier), str(sent)],
                work / "script-send.log")
        records = [item for item in named_records(flash.read_bytes())
                   if item["id"] == 900]
        if (len(records) != 1 or records[0]["filename"] != "MULTI.py" or
                records[0]["data"] != script):
            raise RuntimeError(f"{label}: guest USB changed script bytes")
        scan_sent = work / "scanner-sent.state"
        checked([str(SENDER), str(BUNDLE), str(flash),
                 str(run / "XIPSCAN.py"), "XIPSCAN", str(scan_sent)],
                work / "scanner-send.log")
        installed = guest(work, "installed", flash, scan_sent,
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
        browser_flash = work / "browser.flash"
        shutil.copyfile(flash, browser_flash)
        before = word(work, browser, browser_flash,
                      data("evo_named_read_calls"), "reads-before")
        ran = guest(work, "result", flash, browser, "enter wait=500", 900_000_000)
        lines = history(work, ran, flash, "script-result")
        after = word(work, ran, flash, data("evo_named_read_calls"), "reads-after")
        if expected not in lines[-1] or after <= before:
            raise RuntimeError(f"{label}: expected {expected!r}, got {lines!r}")
        if flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
            raise RuntimeError(f"{label}: XIP image changed")
        if label == "lf":
            trace_flash = work / "trace.flash"
            shutil.copyfile(browser_flash, trace_flash)
            trace = checked([str(CLI), "run", str(BUNDLE), "--flash-file",
                             str(trace_flash), "--load-state", str(browser),
                             "--keys", "enter wait=500", "--max-cycles", "900000000",
                             "--trace-range", f"{native_run:08x}..{native_run + 4:08x}"],
                            work / "native-trace.log")
            if f"N {native_run:08x}:" not in trace:
                raise RuntimeError("multiline script missed native do_run")
        recovery = None
        if label == "missing-separators":
            ran = guest(work, "recovered", flash, ran,
                        "1 add 1 enter wait=300", 600_000_000)
            recovery = history(work, ran, flash, "recovery-result")
            if recovery != ["1+1", "2"]:
                raise RuntimeError(f"script error did not recover: {recovery}")
        quit_state = guest(work, "quit", flash, ran, "yequ wait=300", 300_000_000)
        marker = word(work, quit_state, flash, 0x2009c798, "quit-marker")
        slot = word(work, quit_state, flash, 0x200a75e0, "quit-slot")
        descriptor = word(work, quit_state, flash, 0x2009b21c, "quit-descriptor")
        if marker != 0x71 or slot != 0x00674390 or descriptor != 0:
            raise RuntimeError(f"{label}: Quit did not release OS RAM or restore SmartPad")
        retained = [item for item in named_records(flash.read_bytes())
                    if item["id"] == 900]
        sessions = session_records(flash.read_bytes())
        saved = ([row["text"] for row in parse_record(
            max(sessions, key=lambda item: item["generation"])["bytes"])["rows"]]
                 if sessions else [])
        expected_saved = "2" if recovery else "2, 3, 5"
        if (len(retained) != 1 or retained[0]["data"] != script or
                not saved or saved[-1] != expected_saved):
            raise RuntimeError(f"{label}: script or recovery answer was not saved")
        results[label] = {
            "script_hex": script.hex(), "console": lines,
            "recovery_console": recovery, "saved_answer": saved[-1],
            "native_file_reads": after - before,
            "carrier_sha256": hashlib.sha256(carrier.read_bytes()).hexdigest(),
            "screen_sha256": hashlib.sha256(
                (work / "archive-xip-result.png").read_bytes()).hexdigest(),
            "usual_smartpad_restored": True, "guest_resets": 0,
        }
        print(f"{label}: {lines[-1]}", flush=True)
    report = {
        "firmware_version": "7.1.0.4421", "emulator_only": True,
        "native_image_sha256": hashlib.sha256(image).hexdigest(),
        "native_do_run_address": f"0x{native_run:08x}",
        "native_do_run_traced": True, "cases": results,
        "all_cases_passed": len(results) == len(CASES),
        "physical_hardware": "untested", "evidence_dir": str(run),
    }
    (run / "callback-multiline-summary.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
