"""Check that a key pressed during FlowCE menu drawing is retained."""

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
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT, dump_state


KEYS = "+yequ wait=1 -yequ +down wait=50 -down wait=300"


def replay(run: pathlib.Path, label: str, watch: bool = False) -> dict:
    startup = json.loads((run / "startup-summary.json").read_text())
    if not (startup.get("direct_poll") and startup.get("owned_work_trial")):
        raise RuntimeError("requires an OS-owned direct keypad guest run")
    nm = subprocess.run(["arm-none-eabi-nm", str(run / "attempt-0.elf")],
                        cwd=ROOT, check=True, capture_output=True, text=True).stdout

    def symbol(name: str) -> int:
        match = re.search(rf"^([0-9a-f]+) [A-Za-z] {name}$", nm, re.M)
        if not match:
            raise RuntimeError(f"missing native symbol {name}")
        return int(match[1], 16)

    pc = symbol("key_latch") + int(startup["flash_delta"])
    linked = int(startup["linked_data_base"], 16)
    actual = int(startup["actual_data_base"], 16)
    flash = run / f"draw-key-buffer-{label}.flash"
    shutil.copyfile(run / "main-direct-third.flash", flash)
    state = run / f"draw-key-buffer-{label}.state"
    command = [str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
               "--load-state", str(run / "main-direct-third.state"),
               "--keys", KEYS, "--max-cycles", "500000000",
               "--trace-range", f"{pc:08x}..{pc + 4:08x}",
               "--save-state", str(state), "--screenshot",
               str(run / f"draw-key-buffer-{label}.png")]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    log = result.stdout + result.stderr
    (run / f"draw-key-buffer-{label}.log").write_text(log, encoding="utf-8")
    screenshot = run / f"draw-key-buffer-{label}.png"
    if (result.returncode or "resets: 0 (" not in log or
            f"N {pc:08x}:" not in log or not state.is_file() or not screenshot.is_file()):
        raise RuntimeError(f"{label}: native menu replay failed: {log[-500:]}")

    def read(name: str) -> int:
        address = actual + symbol(name) - linked
        raw = dump_state(state, flash, address, address + 4,
                         run / f"draw-key-buffer-{label}-{name}.bin")
        return int.from_bytes(raw, "little")

    capture_pc = None
    if watch:
        watched_flash = run / f"draw-key-buffer-{label}-watch.flash"
        shutil.copyfile(run / "main-direct-third.flash", watched_flash)
        watch_address = actual + symbol("evo_input_draw_captures") - linked
        watch_command = [str(CLI), "run", str(BUNDLE), "--flash-file", str(watched_flash),
                         "--load-state", str(run / "main-direct-third.state"),
                         "--keys", KEYS, "--max-cycles", "500000000",
                         "--watch-write", f"{watch_address:08x}"]
        watched = subprocess.run(watch_command, cwd=ROOT, capture_output=True, text=True)
        watch_log = watched.stdout + watched.stderr
        (run / f"draw-key-buffer-{label}-watch.log").write_text(watch_log, encoding="utf-8")
        hit = re.search(r"stop: watchpoint pc=0x([0-9a-f]+).*"
                        rf"addr=0x{watch_address:08x}.*value=0x00000001", watch_log)
        last_instruction = int(hit[1], 16) if hit else 0
        if (watched.returncode or "resets: 0 (" not in watch_log or
                not pc <= last_instruction < symbol("evo_input_map") + int(startup["flash_delta"])):
            raise RuntimeError(f"draw capture write did not occur inside native key_latch: "
                               f"{watch_log[-500:]}")
        capture_pc = f"0x{last_instruction:08x}"

    return {"image_sha256": hashlib.sha256((run / "attempt-0.bin").read_bytes()).hexdigest(),
            "bool_latch_control": startup.get("bool_latch_control", False),
            "native_key_latch_pc": f"0x{pc:08x}",
            "capture_write_pc": capture_pc,
            "menu_screen_sha256": hashlib.sha256(screenshot.read_bytes()).hexdigest(),
            "draw_captures": read("evo_input_draw_captures"),
            "key_returns": read("evo_input_returns"),
            "last_code": read("evo_input_last_code"),
            "guest_reset_count": 0}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path,
                        help="new direct-key-buffer image")
    parser.add_argument("--control-run", type=pathlib.Path,
                        help="optional image from before draw-time buffering")
    args = parser.parse_args()
    run = args.run_dir.resolve()
    result = replay(run, "new", watch=True)
    if (result["bool_latch_control"] or result["draw_captures"] < 1 or
            result["key_returns"] != 19 or
            result["last_code"] != 2):
        raise RuntimeError(f"Down was not captured and returned: {result}")
    control = None
    if args.control_run:
        control = replay(args.control_run.resolve(), "control")
        if (not control["bool_latch_control"] or control["draw_captures"] != 0 or
                control["key_returns"] != 18 or
                control["last_code"] != 30009 or
                control["menu_screen_sha256"] == result["menu_screen_sha256"]):
            raise RuntimeError(f"older control did not lose Down: {control}")
    report = {"diagnostic_only": True, "os_version": "7.1.0.4421",
              "guest_keys": KEYS, "new": result, "old_control": control,
              "physical_hardware": "untested"}
    (run / "draw-key-buffer-summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
