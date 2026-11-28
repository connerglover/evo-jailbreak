"""Run explicit normal(...) from an Archive-carried FlowEVO script."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import pathlib
import shutil
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT, dump_state
from demo.flowce.validate_xip_archive_named import named_records
from demo.flowce.validate_xip_archive_session import SENDER, checked, guest
from demo.flowce.validate_xip_on_cancel import last_lines
from demo.flowce.validate_xip_on_irq import symbol
from demo.flowce.validate_flowevo_hardware_launcher import SMARTPAD_SHA256
from PIL import Image

NATIVE_SENDER = ROOT.parent / "ti84evo-emu/target/release/send_native.exe"
EXPRESSION = "normal((X^2-1)/(X-1))"
HOST_EXPRESSION = "normal((x^2-1)/(x-1))"
FILENAME = "NORMAL.py"
SCREEN_SHA256 = "5e694a0cc7e7d34a241d07aae5a6768cadc3e5c93cb22792338bd3d986782f73"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not (startup.get("xip_scan_trial") and startup.get("owned_work_trial") and
            startup.get("xip_reloc_trial") and startup.get("direct_poll") and
            startup["heap_bytes"] >= 200000):
        raise RuntimeError("requires the validated owned XIP FlowEVO run")
    with (ROOT / "demo/flowce/phase0_math.tsv").open(newline="") as stream:
        host = {row["expression"]: row["upstream_host_output"]
                for row in csv.DictReader(stream, delimiter="\t")}
    expected = host[HOST_EXPRESSION]
    source = run / "normal-script-source.py"
    source.write_text(EXPRESSION, encoding="ascii")
    carrier = run / "FEF9000-normal.8mp2"
    checked([sys.executable, str(ROOT / "tools/pack_flowevo_script.py"),
             str(source), "--filename", FILENAME, "--output", str(carrier)],
            run / "normal-script-pack.log")
    flash = run / "normal-script.flash"
    shutil.copyfile(run / "main-direct-third.flash", flash)
    sent = run / "normal-script-sent.state"
    checked([str(NATIVE_SENDER), str(BUNDLE), str(flash), str(carrier), str(sent)],
            run / "normal-script-send.log")
    records = [item for item in named_records(flash.read_bytes())
               if item["id"] == 900]
    if (len(records) != 1 or records[0]["filename"] != FILENAME or
            records[0]["generation"] != 1 or
            records[0]["data"] != EXPRESSION.encode("ascii")):
        raise RuntimeError("guest USB did not retain the exact command")
    scan_sent = run / "normal-scanner-sent.state"
    checked([str(SENDER), str(BUNDLE), str(flash), str(run / "XIPSCAN.py"),
             "XIPSCAN", str(scan_sent)], run / "normal-scanner-send.log")
    installed = guest(run, "normal-installed", flash, scan_sent,
                      "on wait=300 right right right down down enter wait=300 enter wait=500",
                      800_000_000)
    launched = guest(run, "normal-smartpad", flash, installed,
                     "on wait=300 enter wait=300 down down down right right enter wait=500",
                     900_000_000)
    menu = guest(run, "normal-menu", flash, launched,
                 "graph wait=300 down down down down down down enter wait=300",
                 700_000_000)
    browser = guest(run, "normal-browser", flash, menu,
                    "down down down down down enter wait=500", 900_000_000)
    browser_flash = run / "normal-browser.flash"
    shutil.copyfile(flash, browser_flash)
    ran = guest(run, "normal-ran", flash, browser,
                "enter wait=500", 900_000_000)
    elf = run / "attempt-0.elf"
    linked_data = int(startup["linked_data_base"], 16)
    actual_data = int(startup["actual_data_base"], 16)

    def data(name: str) -> int:
        return actual_data + symbol(elf, name) - linked_data

    lines = last_lines(run, ran, flash, data, "normal-script")
    if lines[-1].lower() != expected.lower():
        raise RuntimeError(f"explicit normal() result differs: {lines}, expected {expected}")
    def read_word(state: pathlib.Path, state_flash: pathlib.Path,
                  name: str, label: str) -> int:
        address = data(name)
        return int.from_bytes(dump_state(state, state_flash, address, address + 4,
                                         run / f"normal-{label}-{name}.bin"), "little")

    reads_before = read_word(browser, browser_flash, "evo_named_read_calls", "before")
    reads_after = read_word(ran, flash, "evo_named_read_calls", "after")
    last_id = read_word(ran, flash, "evo_named_last_id", "after")
    generation = read_word(ran, flash, "evo_named_last_generation", "after")
    if reads_after <= reads_before:
        raise RuntimeError("File menu did not read the selected Archive script")
    retained_script = [item for item in named_records(flash.read_bytes())
                       if item["id"] == 900]
    if len(retained_script) != 1 or retained_script[0]["data"] != EXPRESSION.encode("ascii"):
        raise RuntimeError("script carrier changed after native evaluation")
    image = (run / "attempt-0.bin").read_bytes()
    archive = int(startup["archive_address"], 16)
    if flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
        raise RuntimeError("running the script changed the native XIP image")
    screenshot = run / "archive-xip-normal-ran.png"
    screen_hash = hashlib.sha256(screenshot.read_bytes()).hexdigest()
    if screen_hash != SCREEN_SHA256:
        raise RuntimeError(f"explicit normal() screen changed: {screen_hash}")
    trace_flash = run / "normal-script-trace.flash"
    shutil.copyfile(browser_flash, trace_flash)
    actual_run = symbol(elf, "_Z6do_runPKc") + archive - int(
        startup["linked_address"], 16)
    trace = checked([str(CLI), "run", str(BUNDLE), "--flash-file", str(trace_flash),
                     "--load-state", str(browser), "--keys", "enter wait=500",
                     "--max-cycles", "900000000", "--trace-range",
                     f"{actual_run:08x}..{actual_run + 4:08x}"],
                    run / "normal-script-native-trace.log")
    if f"N {actual_run:08x}:" not in trace:
        raise RuntimeError("native FlowCE do_run was not traced")
    def descriptor(state: pathlib.Path, label: str) -> tuple[int, int]:
        raw = dump_state(state, flash, 0x2009b214, 0x2009b250,
                         run / f"normal-{label}-descriptor.bin")
        return (int.from_bytes(raw[8:12], "little"),
                int.from_bytes(raw[56:60], "little"))

    active = descriptor(ran, "active")
    quit_state = guest(run, "normal-quit", flash, ran,
                       "+r1c5 +r1c4 wait=150 -r1c4 -r1c5", 350_000_000)
    released = descriptor(quit_state, "released")
    marker = int.from_bytes(dump_state(quit_state, flash, 0x2009c7bc,
                                       0x2009c7c0, run / "normal-quit-marker.bin"),
                            "little")
    if (active[0] == 0 or released != (0, active[1] - 1) or
            marker != 0x52535452):
        raise RuntimeError(f"script Quit did not release its OS allocation: "
                           f"{active} -> {released}, marker={marker:#x}")
    home = guest(run, "normal-quit-home", flash, quit_state,
                 "r1c4", 200_000_000)
    reopened = guest(run, "normal-reopen", flash, home,
                     "down down down right right enter wait=300", 350_000_000)
    slot = int.from_bytes(dump_state(reopened, flash, 0x200a75e0, 0x200a75e4,
                                     run / "normal-reopened-slot.bin"), "little")
    with Image.open(run / "archive-xip-normal-reopen.png") as screen:
        normal_pixels = hashlib.sha256(screen.convert("RGB").tobytes()).hexdigest()
    if slot != 0x00674390 or normal_pixels != SMARTPAD_SHA256:
        raise RuntimeError("usual SmartPad did not reopen after script Quit")
    report = {"firmware_version": "7.1.0.4421", "diagnostic_only": True,
              "physical_hardware_tested": False,
              "image_sha256": hashlib.sha256(image).hexdigest(),
              "carrier_sha256": hashlib.sha256(carrier.read_bytes()).hexdigest(),
              "script": EXPRESSION, "file": FILENAME,
              "host_reference": expected, "guest_console": lines,
              "script_read_calls": reads_after - reads_before,
              "last_named_id_after_run": last_id,
              "last_named_generation_after_run": generation,
              "native_do_run_address": f"0x{actual_run:08x}",
              "native_do_run_traced": True,
              "screen_sha256": screen_hash,
              "xip_image_unchanged": True,
              "normal_quit_marker": f"0x{marker:08x}",
              "os_allocation_active": list(active),
              "os_allocation_released": list(released),
              "usual_smartpad_restored": True, "guest_reset_count": 0}
    (run / "normal-script-summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
