"""Check one- and two-curve FlowCE tables through the Evo callback image."""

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

from demo.flowce.audit_main_memory import dump_state
from demo.flowce.validate_xip_archive_session import guest
from demo.flowce.validate_xip_on_irq import symbol


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not (startup.get("callback_fiber_trial") and
            startup.get("xip_scan_trial") and startup.get("main1_traced")):
        raise RuntimeError("requires a running owned callback image")
    work = run / "callback-graph-table"
    work.mkdir(exist_ok=True)
    image = (run / "attempt-0.bin").read_bytes()
    archive = int(startup["archive_address"], 16)
    delta = int(startup["actual_data_base"], 16) - int(startup["linked_data_base"], 16)
    cells_address = symbol(run / "attempt-0.elf", "_ZZL5tablevE5cells") + delta
    missing_address = symbol(run / "attempt-0.elf", "evo_diagnostic_missing_calls") + delta

    def read(label: str, state: pathlib.Path, flash: pathlib.Path,
             address: int, count: int) -> bytes:
        return dump_state(state, flash, address, address + count,
                          work / f"{label}-{address:08x}.bin")

    def number(label: str, state: pathlib.Path, flash: pathlib.Path,
               address: int) -> int:
        return int.from_bytes(read(label, state, flash, address, 4), "little")

    def rows(label: str, state: pathlib.Path, flash: pathlib.Path,
             columns: int) -> list[list[str]]:
        raw = read(label, state, flash, cells_address, 9 * columns * 16)
        values = [raw[i:i + 16].split(b"\0", 1)[0].decode("ascii")
                  for i in range(0, len(raw), 16)]
        return [values[i:i + columns] for i in range(0, len(values), columns)]

    def screen(label: str) -> str:
        return hashlib.sha256(
            (work / f"archive-xip-{label}.png").read_bytes()).hexdigest()

    def verify_quit(label: str, state: pathlib.Path,
                    flash: pathlib.Path) -> None:
        if (number(label, state, flash, 0x2009c798) != 0x71 or
                number(label, state, flash, 0x200a75e0) != 0x00674390 or
                number(label, state, flash, 0x2009b21c) != 0):
            raise RuntimeError(f"{label} Quit did not restore SmartPad and release RAM")
        if flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
            raise RuntimeError(f"{label} changed the native Archive image")

    one_flash = work / "one.flash"
    shutil.copyfile(run / "before-smartpad.flash", one_flash)
    source = run / "startup-progress-0.state"
    one_formula = guest(work, "one-formula", one_flash, source,
                        "5 wait=300 xton square add 1 enter wait=300", 1_200_000_000)
    one_graph = guest(work, "one-graph", one_flash, one_formula,
                      "right right right enter wait=500", 700_000_000)
    one_table = guest(work, "one-table", one_flash, one_graph,
                      "trace wait=300", 300_000_000)
    one_down = guest(work, "one-down", one_flash, one_table,
                     "down wait=300", 300_000_000)
    one_up = guest(work, "one-up", one_flash, one_down,
                   "up wait=300", 300_000_000)
    one_rows = {"initial": rows("one-table", one_table, one_flash, 2),
                "down": rows("one-down", one_down, one_flash, 2),
                "up": rows("one-up", one_up, one_flash, 2)}
    expected_one = [[str(x), str(x * x + 1)] for x in range(-4, 5)]
    expected_one_down = [[str(x), str(x * x + 1)] for x in range(0, 9)]
    if one_rows != {"initial": expected_one, "down": expected_one_down,
                    "up": expected_one}:
        raise RuntimeError("one-curve table or scroll rows differ")
    before = number("one-graph", one_graph, one_flash, missing_address)
    after_one = number("one-up", one_up, one_flash, missing_address)
    one_screens = {stage: screen("one-" + stage)
                   for stage in ("table", "down", "up")}
    if not (one_screens["table"] == one_screens["up"] != one_screens["down"]):
        raise RuntimeError("one-curve table did not visually scroll and return")
    one_back = guest(work, "one-back", one_flash, one_up,
                     "clear wait=300", 300_000_000)
    one_quit = guest(work, "one-quit", one_flash, one_back,
                     "yequ wait=300", 300_000_000)
    verify_quit("one-quit", one_quit, one_flash)

    two_flash = work / "two.flash"
    shutil.copyfile(run / "before-smartpad.flash", two_flash)
    two_template = guest(work, "two-template", two_flash, source,
                         "5 wait=300 graph wait=300 down down down enter wait=300 enter wait=300",
                         1_200_000_000)
    two_list = guest(work, "two-list", two_flash, two_template,
                     "2nd sub xton comma xton square 2nd add wait=300", 600_000_000)
    two_graph = guest(work, "two-graph", two_flash, two_list,
                      "enter wait=300 xton enter wait=600", 900_000_000)
    two_table = guest(work, "two-table", two_flash, two_graph,
                      "trace wait=300", 400_000_000)
    two_down = guest(work, "two-down", two_flash, two_table,
                     "down wait=300", 300_000_000)
    two_up = guest(work, "two-up", two_flash, two_down,
                   "up wait=300", 300_000_000)
    two_rows = {"initial": rows("two-table", two_table, two_flash, 3),
                "down": rows("two-down", two_down, two_flash, 3),
                "up": rows("two-up", two_up, two_flash, 3)}
    expected_two = [[str(x), str(x), str(x * x)] for x in range(-4, 5)]
    expected_two_down = [[str(x), str(x), str(x * x)] for x in range(0, 9)]
    if two_rows != {"initial": expected_two, "down": expected_two_down,
                    "up": expected_two}:
        raise RuntimeError("two-curve table or scroll rows differ")
    after_two = number("two-up", two_up, two_flash, missing_address)
    two_screens = {stage: screen("two-" + stage)
                   for stage in ("table", "down", "up")}
    if not (two_screens["table"] == two_screens["up"] != two_screens["down"] and
            two_screens["table"] != one_screens["table"]):
        raise RuntimeError("two-curve table did not visually scroll and return")
    two_back = guest(work, "two-back", two_flash, two_up,
                     "clear wait=300", 300_000_000)
    two_quit = guest(work, "two-quit", two_flash, two_back,
                     "yequ wait=300", 300_000_000)
    verify_quit("two-quit", two_quit, two_flash)
    if (before, after_one, after_two) != (1, 1, 1):
        raise RuntimeError("graph tables used an unresolved native service")
    report = {
        "firmware_version": "7.1.0.4421", "emulator_only": True,
        "native_image_sha256": hashlib.sha256(image).hexdigest(),
        "one_curve": {"input": "x^2+1", "columns": ["x", "y"],
                      "rows": one_rows, "screens_sha256": one_screens,
                      "normal_quit_released_allocation": True},
        "two_curves": {"input": "plot([x,x^2],x)",
                       "columns": ["x", "y1", "y2"],
                       "rows": two_rows, "screens_sha256": two_screens,
                       "normal_quit_released_allocation": True},
        "placeholder_service_calls": [before, after_one, after_two],
        "guest_resets_each_step": 0, "physical_hardware": "untested",
        "evidence_dir": str(work),
    }
    (run / "callback-graph-table-summary.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
