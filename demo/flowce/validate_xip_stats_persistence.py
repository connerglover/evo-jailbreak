"""Verify statistics lists survive FlowEVO Quit and a fresh emulator boot."""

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

from demo.flowce.audit_main_memory import BUNDLE, ROOT
from demo.flowce.probe_main_session import parse_record
from demo.flowce.probe_main_session_archive import records
from demo.flowce.validate_xip_archive_session import SENDER, checked, guest

RESTORED_SCREEN = "e014834d90eae9e3f7960cea7291b76c623f130f0531da857e1d9fb49b306caf"
RESTORED_FIT_SCREEN = "33f57ef742b3c64a89a7ddb912d44f26d0621c1429ab7f21a6992e897f3cd62f"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    if not (run / "stats-summary.json").is_file():
        raise RuntimeError("run validate_xip_stats.py first")
    source_flash = run / "stats-verify.flash"
    source_state = run / "archive-xip-stats-pairs.state"
    console = guest(run, "stats-persist-exit", source_flash, source_state,
                    "clear wait=500", 500_000_000)
    checked([sys.executable, str(ROOT / "demo/flowce/probe_main_quit.py"),
             str(run), "--start-flash", str(source_flash),
             "--start-state", str(console)], run / "stats-quit.log")
    quit_report = json.loads((run / "quit-summary.json").read_text())
    lifecycle = quit_report.get("os_allocator_lifecycle")
    if (not quit_report.get("reopen_screen_matches") or not lifecycle or
            not lifecycle["firmware_release_traced"] or
            lifecycle["before"] != lifecycle["after_quit"]):
        raise RuntimeError("statistics Quit did not restore SmartPad and release OS RAM")
    saved_flash = run / "quit-home.flash"
    available = records(saved_flash.read_bytes())
    if not available:
        raise RuntimeError("statistics Quit did not save an Archive session")
    latest = max(available, key=lambda item: item["generation"])
    decoded = parse_record(latest["bytes"])
    if decoded["state_length"] < 98:
        raise RuntimeError("saved Giac state is too short for statistics lists")
    fresh_flash = run / "stats-persist-fresh.flash"
    shutil.copyfile(saved_flash, fresh_flash)
    sent = run / "stats-persist-scanner-sent.state"
    checked([str(SENDER), str(BUNDLE), str(fresh_flash), str(run / "XIPSCAN.py"),
             "XIPSCAN", str(sent)], run / "stats-persist-send.log")
    installed = guest(run, "stats-persist-installed", fresh_flash, sent,
                      "on wait=300 right right right down down enter wait=300 enter wait=500",
                      800_000_000)
    launched = guest(run, "stats-persist-smartpad", fresh_flash, installed,
                     "on wait=300 enter wait=300 down down down right right enter wait=500",
                     900_000_000)
    data = guest(run, "stats-persist-data", fresh_flash, launched,
                 "graph wait=300 down down down down enter wait=500", 800_000_000)
    digest = hashlib.sha256((run / "archive-xip-stats-persist-data.png").read_bytes()).hexdigest()
    if digest != RESTORED_SCREEN:
        raise RuntimeError(f"saved statistics lists did not reopen: {digest}")
    guest(run, "stats-persist-linear", fresh_flash, data,
          "zoom wait=300 enter wait=500", 900_000_000)
    fit_digest = hashlib.sha256(
        (run / "archive-xip-stats-persist-linear.png").read_bytes()).hexdigest()
    if fit_digest != RESTORED_FIT_SCREEN:
        raise RuntimeError(f"restored statistics lists did not recompute linear fit: {fit_digest}")
    startup = json.loads((run / "startup-summary.json").read_text())
    image = (run / "attempt-0.bin").read_bytes()
    archive = int(startup["archive_address"], 16)
    if fresh_flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
        raise RuntimeError("statistics persistence changed the XIP executable")
    report = {"diagnostic_only": True, "os_version": "7.1.0.4421",
              "saved_session_generation": latest["generation"],
              "saved_giac_state_bytes": decoded["state_length"],
              "input_lists_visibly_restored": {"L1": [1, 2, 3, 4], "L2": [3, 5, 7, 9]},
              "restored_screen_sha256": digest,
              "recomputed_linear_fit_screen_sha256": fit_digest,
              "firmware_release_traced": True,
              "os_handle_count_restored": True,
              "fresh_boot_scanner_reinstalled": True,
              "xip_image_unchanged": True,
              "physical_hardware": "untested"}
    (run / "stats-persistence-summary.json").write_text(
        json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
