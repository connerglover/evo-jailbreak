"""Replay the owned PIC FlowEVO callback fiber through guest keys and Quit.

This validates only the supplied OS in the emulator. It does not produce a
hardware installer or establish physical stack and allocation stability.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import shutil
import subprocess
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))
from demo.flowce.probe_main_session import parse_record
from demo.flowce.probe_main_session_archive import records
from demo.flowce.audit_main_memory import dump_state
from validate_launcher_hook import read_word

BUNDLE = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
CLI = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
SENDER = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"


def checked(command: list[str]) -> str:
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f"{command[:5]} failed: {(result.stdout + result.stderr)[-1000:]}")
    return result.stdout + result.stderr


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path,
                        help="evidence_dir from probe_phase3_guest.py --main-fiber")
    args = parser.parse_args()
    source = args.run_dir.resolve()
    startup = json.loads((source / "startup-summary.json").read_text())
    if not all(startup.get(key) for key in (
            "callback_fiber_trial", "owned_pic_data_trial", "owned_work_trial",
            "xip_reloc_trial", "xip_scan_trial", "main1_traced")):
        raise RuntimeError("source is not an owned XIP callback-fiber startup")
    if startup["fiber_state"] != 1 or startup["key_waits"] < 1:
        raise RuntimeError("source fiber is not waiting at the splash")

    state = source / "startup-progress-0.state"
    flash = source / "callback-fiber-verify.flash"
    if not all(path.is_file() for path in (state, source / "before-smartpad.flash")):
        raise RuntimeError("source state or matching flash is missing")
    shutil.copyfile(source / "before-smartpad.flash", flash)
    linked_entry = int(startup["linked_address"], 16)
    symbol_sets = [(candidate, checked(["arm-none-eabi-nm", str(candidate)]))
                   for candidate in sorted(source.glob("attempt-*.elf"))]
    selected = [(candidate, symbols) for candidate, symbols in symbol_sets
                if re.search(rf"^{linked_entry:08x} T evo_entry$", symbols, re.M)]
    if len(selected) != 1:
        raise RuntimeError("could not identify the linked ELF for the selected image")
    elf, symbols = selected[0]
    linked_data = int(startup["linked_data_base"], 16)
    actual_data = int(startup["actual_data_base"], 16)

    def address(symbol: str) -> int:
        match = re.search(rf"^([0-9a-f]+) [A-Za-z] {re.escape(symbol)}$",
                          symbols, re.M)
        if not match:
            raise RuntimeError(f"missing symbol {symbol}")
        return int(match[1], 16) - linked_data + actual_data

    def word(saved: pathlib.Path, at: int,
             flash_image: pathlib.Path = flash) -> int:
        return read_word(CLI, BUNDLE, flash_image, saved, at)[0]

    def step(label: str, previous: pathlib.Path, keys: str,
             cycles: int, flash_image: pathlib.Path = flash) -> pathlib.Path:
        target = source / f"callback-{label}.state"
        screenshot = source / f"callback-{label}.png"
        report = checked([str(CLI), "run", str(BUNDLE), "--flash-file", str(flash_image),
                          "--load-state", str(previous), "--keys", keys,
                          "--max-cycles", str(cycles), "--save-state", str(target),
                          "--screenshot", str(screenshot)])
        (source / f"callback-{label}.txt").write_text(report, encoding="utf-8")
        if "stop: cycle-limit" not in report or "resets: 0" not in report:
            raise RuntimeError(f"{label} did not complete without guest reset: {report[-300:]}")
        return target

    five = step("five", state, "5 wait=300", 250_000_000)
    five_returns = word(five, address("evo_input_returns"))
    five_events = word(five, address("evo_main_guest_key_events"))
    five_yields = word(five, address("evo_ce_input_yields"))
    five_resumes = word(five, address("evo_ce_input_resumes"))
    if (five_returns < 1 or five_events < 1 or five_yields < 1 or five_resumes < 1 or
            word(five, address("evo_main_fiber_state_code")) != 1 or
            word(five, 0x200A75E0) != 0x2009C7A0 or
            word(five, 0x2009C7B8) != 0x4D41494E or
            word(five, 0x2009C7C0) != actual_data or
            word(five, 0x2009B21C) != actual_data - 8):
        raise RuntimeError("5 did not resume the same owned fiber and hook")

    one = step("one", five, "1 wait=300", 250_000_000)
    one_returns = word(one, address("evo_input_returns"))
    one_events = word(one, address("evo_main_guest_key_events"))
    if (one_returns <= five_returns or one_events <= five_events or
            word(one, address("evo_main_fiber_state_code")) != 1):
        raise RuntimeError("1 did not reach the editor through a second callback")

    quit_state = step("quit", one, "yequ wait=300", 250_000_000)
    quit_path = word(quit_state, 0x2009C798)
    save_calls = word(quit_state, address("evo_archive_save_calls"))
    save_failures = word(quit_state, address("evo_archive_save_failures"))
    save_generation = word(quit_state, address("evo_archive_last_generation"))
    saved = records(flash.read_bytes())
    saved_rows = [row["text"] for row in parse_record(saved[0]["bytes"])["rows"]] if len(saved) == 1 else []
    if (word(quit_state, 0x200A75E0) != 0x00674390 or
            quit_path != 0x71 or
            save_calls != 1 or save_failures != 0 or save_generation != 1 or
            len(saved) != 1 or saved[0]["generation"] != 1 or saved_rows != ["1"] or
            word(quit_state, 0x2009C7B4) != 0 or
            word(quit_state, 0x2009C7B8) != 0 or
            word(quit_state, 0x2009C7BC) != 0x52535452 or
            word(quit_state, 0x2009C7C0) != 0 or
            word(quit_state, 0x2009B21C) != 0):
        raise RuntimeError(f"Quit did not save typed history, finish FlowCE normally, restore SmartPad, and release the allocation (path={quit_path:#x}, saves={save_calls}/{save_failures}, rows={saved_rows})")

    reopened = step("reopen", quit_state,
                    "down down down right right enter wait=300", 450_000_000)
    if word(reopened, 0x200A75E0) != 0x00674390:
        raise RuntimeError("original SmartPad was not retained on reopen")
    screenshots = {label: source / f"callback-{label}.png"
                   for label in ("five", "one", "quit", "reopen")}
    hashes = {label: hashlib.sha256(path.read_bytes()).hexdigest()
              for label, path in screenshots.items()}
    if len(set(hashes.values())) != 4:
        raise RuntimeError("editor, typed key, Home, and SmartPad screens did not differ")
    fresh_flash = source / "callback-fresh.flash"
    shutil.copyfile(flash, fresh_flash)
    fresh_sent = source / "callback-fresh-sent.state"
    checked([str(SENDER), str(BUNDLE), str(fresh_flash),
             str(source / "XIPSCAN.py"), "XIPSCAN", str(fresh_sent)])
    fresh_installed = step("fresh-install", fresh_sent,
                           "on wait=300 right right right down down enter wait=300 enter wait=500",
                           800_000_000, fresh_flash)
    fresh_splash = step("fresh-splash", fresh_installed,
                        "on wait=300 enter wait=300 down down down right right enter wait=500",
                        900_000_000, fresh_flash)
    restored_length = word(fresh_splash, address("evo_session_length"), fresh_flash)
    if restored_length != len(saved[0]["bytes"]):
        raise RuntimeError("fresh callback launch restored the wrong session length")
    restored = dump_state(fresh_splash, fresh_flash,
                          address("evo_session_bytes"),
                          address("evo_session_bytes") + restored_length,
                          source / "callback-restored-session.bin")
    if (word(fresh_splash, address("evo_archive_load_calls"), fresh_flash) != 1 or
            word(fresh_splash, address("evo_archive_last_generation"), fresh_flash) != 1 or
            word(fresh_splash, address("Last_Line"), fresh_flash) != 1 or
            restored != saved[0]["bytes"]):
        raise RuntimeError("fresh callback launch did not restore the saved session")

    # Exercise the native CAS after four separate callback key deliveries.
    # The session test above only proves that an editor can accept one digit.
    calc_flash = source / "callback-calc.flash"
    shutil.copyfile(source / "before-smartpad.flash", calc_flash)
    calc = step("calc", state, "5 wait=300 1 add 1 enter wait=700",
                1_200_000_000, calc_flash)
    line_count = word(calc, address("Last_Line"), calc_flash)
    if line_count != 2:
        raise RuntimeError(f"callback calculation produced {line_count} history rows")
    line_base = word(calc, address("Line"), calc_flash)
    calc_rows = []
    for index in range(line_count):
        row_pointer = word(calc, line_base + 16 * index, calc_flash)
        row_bytes = dump_state(calc, calc_flash, row_pointer, row_pointer + 64,
                               source / f"callback-calc-row-{index}.bin")
        calc_rows.append(row_bytes.split(b"\0", 1)[0].decode("latin1"))
    calc_input_returns = word(calc, address("evo_input_returns"), calc_flash)
    calc_key_events = word(calc, address("evo_main_guest_key_events"), calc_flash)
    if (calc_rows != ["1+1", "2"] or calc_input_returns < 5 or
            calc_key_events < 5 or
            word(calc, address("evo_main_fiber_state_code"), calc_flash) != 1 or
            word(calc, 0x2009B21C, calc_flash) != actual_data - 8 or
            word(calc, 0x200A75E0, calc_flash) != 0x2009C7A0):
        raise RuntimeError(f"callback CAS result or fiber state differed: {calc_rows}")
    calc_quit = step("calc-quit", calc, "yequ wait=300", 250_000_000, calc_flash)
    calc_saved = records(calc_flash.read_bytes())
    calc_saved_history = {
        item["generation"]: [row["text"] for row in
                             parse_record(item["bytes"])["rows"]]
        for item in calc_saved
    }
    if (word(calc_quit, 0x2009C798, calc_flash) != 0x71 or
            word(calc_quit, 0x200A75E0, calc_flash) != 0x00674390 or
            calc_saved_history != {1: ["1+1"], 2: calc_rows}):
        raise RuntimeError("callback calculation was not saved on normal Quit")

    graph_flash = source / "callback-graph.flash"
    shutil.copyfile(source / "before-smartpad.flash", graph_flash)
    graph_formula = step("graph-formula", state,
                         "5 wait=300 xton square add 1 enter wait=300",
                         1_200_000_000, graph_flash)
    graph_view = step("graph-view", graph_formula,
                      "right right right enter wait=500", 700_000_000,
                      graph_flash)
    graph_wait = dump_state(graph_view, graph_flash,
                            address("getkey_console"),
                            address("getkey_console") + 1,
                            source / "callback-graph-console-wait.bin")
    if (graph_wait != b"\0" or
            word(graph_view, address("evo_main_fiber_state_code"), graph_flash) != 1 or
            word(graph_view, 0x2009B21C, graph_flash) != actual_data - 8):
        raise RuntimeError("graph was not waiting outside the console on the owned fiber")
    graph_quit = step("graph-quit", graph_view, "yequ wait=300",
                      300_000_000, graph_flash)
    graph_saved = {
        item["generation"]: [row["text"] for row in
                             parse_record(item["bytes"])["rows"]]
        for item in records(graph_flash.read_bytes())
    }
    expected_graph = ["x^(2)+1", "x^2+1", "plot(x^2+1)"]
    if (word(graph_quit, 0x2009C798, graph_flash) != 0x71 or
            word(graph_quit, 0x200A75E0, graph_flash) != 0x00674390 or
            word(graph_quit, 0x2009B21C, graph_flash) != 0 or
            graph_saved != {2: expected_graph, 3: expected_graph + ["Graph"]}):
        raise RuntimeError(f"graph Quit did not unwind and save: {graph_saved}")
    graph_reopen = step("graph-reopen", graph_quit,
                        "down down down right right enter wait=300",
                        450_000_000, graph_flash)
    if word(graph_reopen, 0x200A75E0, graph_flash) != 0x00674390:
        raise RuntimeError("graph Quit did not preserve usual SmartPad")

    menu_flash = source / "callback-menu.flash"
    shutil.copyfile(source / "before-smartpad.flash", menu_flash)
    menu = step("menu", state, "5 wait=300 alpha yequ wait=300",
                700_000_000, menu_flash)
    menu_console = dump_state(menu, menu_flash, address("getkey_console"),
                              address("getkey_console") + 1,
                              source / "callback-menu-console-wait.bin")
    if (menu_console != b"\0" or
            word(menu, address("evo_main_last_raw_key"), menu_flash) != 0xe025 or
            word(menu, 0x200A75E0, menu_flash) != 0x2009C7A0):
        raise RuntimeError("Alpha+Y= did not reach FlowCE's F1 menu")
    menu_quit = step("menu-quit", menu, "yequ wait=300",
                     300_000_000, menu_flash)
    menu_saved = records(menu_flash.read_bytes())
    if (word(menu_quit, 0x2009C798, menu_flash) != 0x71 or
            word(menu_quit, 0x200A75E0, menu_flash) != 0x00674390 or
            word(menu_quit, 0x2009B21C, menu_flash) != 0 or
            len(menu_saved) != 1 or menu_saved[0]["generation"] != 1):
        raise RuntimeError("menu Quit did not unwind, save, and release RAM")

    shifted_flash = source / "callback-shift-quit.flash"
    shutil.copyfile(source / "before-smartpad.flash", shifted_flash)
    shifted_quit = step("shift-quit", state,
                        "5 wait=300 1 wait=300 2nd yequ wait=300",
                        900_000_000, shifted_flash)
    shifted_saved = records(shifted_flash.read_bytes())
    shifted_rows = ([row["text"] for row in
                     parse_record(shifted_saved[0]["bytes"])["rows"]]
                    if len(shifted_saved) == 1 else [])
    if (word(shifted_quit, 0x2009C798, shifted_flash) != 0x71 or
            word(shifted_quit, 0x200A75E0, shifted_flash) != 0x00674390 or
            word(shifted_quit, 0x2009B21C, shifted_flash) != 0 or
            shifted_rows != ["1"]):
        raise RuntimeError("2nd+Y= did not save and restore SmartPad")

    factor_flash = source / "callback-factor.flash"
    shutil.copyfile(source / "before-smartpad.flash", factor_flash)
    factor_menu = step("factor-menu", state,
                       "5 wait=300 alpha yequ wait=300", 700_000_000,
                       factor_flash)
    factor_insert = step("factor-insert", factor_menu,
                         "down down enter wait=300", 500_000_000,
                         factor_flash)
    factor_result = step("factor-result", factor_insert,
                         "2 enter wait=500", 700_000_000, factor_flash)
    factor_count = word(factor_result, address("Last_Line"), factor_flash)
    if factor_count != 2:
        raise RuntimeError(f"F1 Factor produced {factor_count} history rows")
    factor_base = word(factor_result, address("Line"), factor_flash)
    factor_rows = []
    for index in range(factor_count):
        row_pointer = word(factor_result, factor_base + 16 * index, factor_flash)
        row_bytes = dump_state(factor_result, factor_flash,
                               row_pointer, row_pointer + 64,
                               source / f"callback-factor-row-{index}.bin")
        factor_rows.append(row_bytes.split(b"\0", 1)[0].decode("latin1"))
    if factor_rows != ["factor(2)", "2"]:
        raise RuntimeError(f"F1 Factor did not calculate through native CAS: {factor_rows}")
    factor_quit = step("factor-quit", factor_result, "2nd yequ wait=300",
                       300_000_000, factor_flash)
    factor_records = records(factor_flash.read_bytes())
    factor_latest = max(factor_records, key=lambda item: item["generation"])
    factor_saved = [row["text"] for row in
                    parse_record(factor_latest["bytes"])["rows"]]
    if (word(factor_quit, 0x2009C798, factor_flash) != 0x71 or
            word(factor_quit, 0x200A75E0, factor_flash) != 0x00674390 or
            factor_saved != factor_rows):
        raise RuntimeError("F1 Factor result was not saved on Quit")
    result = {
        "firmware_version": "7.1.0.4421", "emulator_only": True,
        "guest_usb_delivery": True, "main1_traced": True,
        "archive_address": startup["archive_address"],
        "image_sha256": hashlib.sha256((source / "attempt-0.bin").read_bytes()).hexdigest(),
        "owned_data_base": startup["actual_data_base"],
        "five_input_returns": five_returns, "five_key_events": five_events,
        "five_fiber_yields": five_yields, "five_fiber_resumes": five_resumes,
        "one_input_returns": one_returns, "one_key_events": one_events,
        "quit_restored_original_smartpad": True,
        "quit_flowce_main_returned": True,
        "quit_session_save_calls": save_calls,
        "quit_session_save_failures": save_failures,
        "quit_session_generation": save_generation,
        "quit_saved_history": saved_rows,
        "quit_archive_record_sha256": hashlib.sha256(saved[0]["bytes"]).hexdigest(),
        "fresh_boot_session_restored": True,
        "callback_calculation_passed": True,
        "callback_calculation_history": calc_rows,
        "callback_calculation_input_returns": calc_input_returns,
        "callback_calculation_key_events": calc_key_events,
        "callback_calculation_saved_on_quit": True,
        "callback_calculation_archive_generations": calc_saved_history,
        "callback_calculation_screen_sha256": hashlib.sha256(
            (source / "callback-calc.png").read_bytes()).hexdigest(),
        "callback_graph_quit_saved": True,
        "callback_graph_history": graph_saved[3],
        "callback_graph_reopened_smartpad": True,
        "callback_graph_screen_sha256": hashlib.sha256(
            (source / "callback-graph-view.png").read_bytes()).hexdigest(),
        "callback_alpha_yequ_f1_menu": True,
        "callback_menu_quit_saved": True,
        "callback_menu_screen_sha256": hashlib.sha256(
            (source / "callback-menu.png").read_bytes()).hexdigest(),
        "callback_second_yequ_quit_saved": True,
        "callback_f1_factor_history": factor_rows,
        "callback_f1_factor_saved_on_quit": True,
        "callback_f1_factor_screen_sha256": hashlib.sha256(
            (source / "callback-factor-result.png").read_bytes()).hexdigest(),
        "quit_released_category0_allocation": True,
        "usual_smartpad_reopened": True, "guest_resets_each_step": 0,
        "screenshots_sha256": hashes,
        "screenshots": {label: str(path) for label, path in screenshots.items()},
        "physical_hardware": "untested",
        "hardware_ready": False,
        "evidence_dir": str(source),
    }
    (source / "callback-fiber-summary.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
