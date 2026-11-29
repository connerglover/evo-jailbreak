"""Replay original statistics and fresh-boot list recovery in the callback image."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import statistics
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from demo.flowce.audit_main_memory import BUNDLE, dump_state
from demo.flowce.probe_main_session import parse_record
from demo.flowce.probe_main_session_archive import records as session_records
from demo.flowce.validate_xip_archive_session import SENDER, checked, guest
from demo.flowce.validate_xip_on_irq import symbol

X_VALUES = [1, 2, 3, 4]
Y_VALUES = [3, 5, 7, 9]
REFERENCE_SCREENS = {
    "summary": "c78e5e3054b3299e3e55030ad1402710191c51a9d1754ee74e9b196f140fc7c6",
    "linear": "643a2a2e7ecfc3a67f3aa1ab67181306e0878c3357bd1477d188673c03c95452",
    "restored": "550da9117873812433697d3b527254b723c9934cb46ab6631af05bf812ddd4ec",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    callback = json.loads((run / "callback-fiber-summary.json").read_text())
    if not (startup.get("callback_fiber_trial") and startup.get("xip_scan_trial")
            and callback.get("fresh_boot_session_restored")):
        raise RuntimeError("requires validated callback image and fresh boot")
    work = run / "callback-stats"
    work.mkdir(exist_ok=True)
    image = (run / "attempt-0.bin").read_bytes()
    archive = int(startup["archive_address"], 16)
    data_delta = (int(startup["actual_data_base"], 16) -
                  int(startup["linked_data_base"], 16))
    missing_address = symbol(run / "attempt-0.elf", "evo_diagnostic_missing_calls") + data_delta

    def word(state: pathlib.Path, flash: pathlib.Path,
             address: int, label: str) -> int:
        raw = dump_state(state, flash, address, address + 4,
                         work / f"{label}.bin")
        return int.from_bytes(raw, "little")

    def screen_hash(label: str) -> str:
        return hashlib.sha256(
            (work / f"archive-xip-{label}.png").read_bytes()).hexdigest()

    flash = work / "stats.flash"
    shutil.copyfile(run / "before-smartpad.flash", flash)
    source = run / "startup-progress-0.state"
    missing_before = word(source, flash, missing_address, "missing-before")
    data = guest(work, "data", flash, source,
                 "5 wait=300 graph wait=300 down down down down enter wait=500",
                 900_000_000)
    filled = guest(work, "filled", flash, data,
                   "1 enter wait=300 2 enter wait=300 3 enter wait=300 4 enter wait=500",
                   900_000_000)
    summary = guest(work, "summary", flash, filled,
                    "alpha yequ wait=500", 700_000_000)
    paired = guest(work, "paired", flash, filled,
                   "up up up up right 3 enter wait=200 5 enter wait=200 "
                   "7 enter wait=200 9 enter wait=500", 900_000_000)
    fit_menu = guest(work, "fit-menu", flash, paired,
                     "zoom wait=300", 700_000_000)
    linear = guest(work, "linear", flash, fit_menu,
                   "enter wait=500", 800_000_000)
    digests = {name: screen_hash(name) for name in
               ("filled", "summary", "paired", "linear")}
    if len(set(digests.values())) != 4:
        raise RuntimeError("statistics screen stages did not differ")
    if any(digests[name] != expected for name, expected in
           REFERENCE_SCREENS.items() if name in digests):
        raise RuntimeError("statistics summary or linear-fit screen changed")
    missing_after = word(linear, flash, missing_address, "missing-after")
    if missing_after != missing_before:
        raise RuntimeError("statistics used an unresolved native service")
    regression = statistics.linear_regression(X_VALUES, Y_VALUES)
    reference = {
        "mean": statistics.mean(X_VALUES),
        "median": statistics.median(X_VALUES),
        "q1": statistics.median(X_VALUES[:2]),
        "q3": statistics.median(X_VALUES[2:]),
        "slope": regression.slope,
        "intercept": regression.intercept,
        "r_squared": statistics.correlation(X_VALUES, Y_VALUES)**2,
    }
    if reference != {"mean": 2.5, "median": 2.5, "q1": 1.5, "q3": 3.5,
                     "slope": 2.0, "intercept": 1.0, "r_squared": 1.0}:
        raise RuntimeError("independent statistics reference changed")
    quit_state = guest(work, "quit", flash, linear,
                       "yequ wait=300", 400_000_000)
    if (word(quit_state, flash, 0x2009c798, "quit-marker") != 0x71 or
            word(quit_state, flash, 0x200a75e0, "quit-slot") != 0x00674390 or
            word(quit_state, flash, 0x2009b21c, "quit-allocation") != 0):
        raise RuntimeError("statistics Quit did not restore SmartPad and release RAM")
    sessions = session_records(flash.read_bytes())
    if not sessions:
        raise RuntimeError("statistics Quit did not save a session")
    latest = max(sessions, key=lambda item: item["generation"])
    decoded = parse_record(latest["bytes"])
    if decoded["state_length"] < 98:
        raise RuntimeError("saved Giac state is too short for both statistics lists")
    if flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
        raise RuntimeError("statistics changed the native XIP image")

    fresh_flash = work / "fresh.flash"
    shutil.copyfile(flash, fresh_flash)
    sent = work / "fresh-scanner-sent.state"
    checked([str(SENDER), str(BUNDLE), str(fresh_flash),
             str(run / "XIPSCAN.py"), "XIPSCAN", str(sent)],
            work / "fresh-scanner-send.log")
    installed = guest(work, "fresh-installed", fresh_flash, sent,
                      "on wait=300 right right right down down enter wait=300 enter wait=500",
                      800_000_000)
    splash = guest(work, "fresh-splash", fresh_flash, installed,
                   "on wait=300 enter wait=300 down down down right right enter wait=500",
                   900_000_000)
    restored = guest(work, "restored", fresh_flash, splash,
                     "5 wait=300 graph wait=300 down down down down enter wait=500",
                     900_000_000)
    restored_fit = guest(work, "restored-fit", fresh_flash, restored,
                         "zoom wait=300 enter wait=500", 900_000_000)
    restored_digests = {name: screen_hash(name) for name in
                        ("restored", "restored-fit")}
    if (restored_digests["restored"] == restored_digests["restored-fit"] or
            restored_digests["restored"] != REFERENCE_SCREENS["restored"] or
            restored_digests["restored-fit"] != digests["linear"] or
            fresh_flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image):
        raise RuntimeError("fresh-boot statistics or XIP image differed")
    report = {
        "firmware_version": "7.1.0.4421", "emulator_only": True,
        "native_image_sha256": hashlib.sha256(image).hexdigest(),
        "input_lists": {"L1": X_VALUES, "L2": Y_VALUES},
        "independent_host_reference": reference,
        "initial_screens_sha256": digests,
        "saved_session_generation": latest["generation"],
        "saved_giac_state_bytes": decoded["state_length"],
        "fresh_boot_scanner_reinstalled": True,
        "restored_screens_sha256": restored_digests,
        "placeholder_service_calls_before": missing_before,
        "placeholder_service_calls_after": missing_after,
        "normal_quit_released_allocation": True,
        "guest_resets_each_step": 0,
        "physical_hardware": "untested", "evidence_dir": str(run),
    }
    (run / "callback-stats-summary.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
