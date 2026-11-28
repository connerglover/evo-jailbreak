"""Verify upstream FlowCE's idle menu preparation in an Evo guest run."""

from __future__ import annotations

import argparse
import hashlib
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

from demo.flowce.audit_main_memory import ROOT, dump_state
from demo.flowce.validate_xip_archive_session import guest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    parser.add_argument("--control-run", type=pathlib.Path,
                        help="earlier same-config image without idle preparation")
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not (startup.get("direct_poll") and startup.get("owned_work_trial")):
        raise RuntimeError("requires an OS-owned direct keypad guest run")
    linked = int(startup["linked_data_base"], 16)
    actual = int(startup["actual_data_base"], 16)
    nm = subprocess.run(["arm-none-eabi-nm", str(run / "attempt-0.elf")],
                        cwd=ROOT, check=True, capture_output=True, text=True).stdout
    symbols = {}
    for name in ("evo_input_warm_calls", "evo_input_returns", "getkey_console",
                 "_ZZ10focus_warmE4next", "_ZL2KP"):
        match = re.search(rf"^([0-9a-f]+) [A-Za-z] {re.escape(name)}$", nm, re.M)
        if not match:
            raise RuntimeError(f"missing guest symbol {name}")
        symbols[name] = actual + int(match[1], 16) - linked

    flash = run / "menu-warm.flash"
    shutil.copyfile(run / "main-direct-third.flash", flash)
    base = run / "main-direct-third.state"

    def read(state: pathlib.Path, name: str, length: int, label: str) -> bytes:
        address = symbols[name]
        return dump_state(state, flash, address, address + length,
                          run / f"menu-warm-{label}-{name}.bin")

    def word(state: pathlib.Path, name: str, label: str) -> int:
        return struct.unpack("<I", read(state, name, 4, label))[0]

    before_calls = word(base, "evo_input_warm_calls", "before")
    before_keys = word(base, "evo_input_returns", "before")
    before_next = read(base, "_ZZ10focus_warmE4next", 1, "before")[0]
    if read(base, "getkey_console", 1, "before") != b"\x01":
        raise RuntimeError("guest is not waiting at the upstream console")
    waited = guest(run, "menu-warm-wait", flash, base, "wait=2500", 500_000_000)
    log = (run / "archive-xip-menu-warm-wait.log").read_text(encoding="utf-8")
    if not re.search(r"^resets: 0 ", log, re.M):
        raise RuntimeError("guest reset while preparing menus")
    after_calls = word(waited, "evo_input_warm_calls", "after")
    after_keys = word(waited, "evo_input_returns", "after")
    after_next = read(waited, "_ZZ10focus_warmE4next", 1, "after")[0]
    kept = struct.unpack("<7I", read(waited, "_ZL2KP", 28, "after"))
    if after_calls <= before_calls or after_keys != before_keys:
        raise RuntimeError("menu warming did not run during a keyless console wait")
    if after_next < before_next or after_next == 0 or not any(kept):
        raise RuntimeError(f"upstream preview cache was not prepared: "
                           f"next {before_next}->{after_next}, pointers {kept}")
    if any(pointer and not (actual <= pointer < actual + 500_000) for pointer in kept):
        raise RuntimeError("upstream preview cache points outside the OS-owned arena")
    report = {
        "diagnostic_only": True, "os_version": "7.1.0.4421",
        "image_sha256": hashlib.sha256((run / "attempt-0.bin").read_bytes()).hexdigest(),
        "warm_calls_before": before_calls, "warm_calls_after": after_calls,
        "upstream_next_menu_before": before_next,
        "upstream_next_menu_after": after_next,
        "cached_menu_count": sum(bool(pointer) for pointer in kept),
        "key_returns_before": before_keys, "key_returns_after": after_keys,
        "guest_reset_count": 0,
        "physical_hardware": "untested",
    }
    if args.control_run:
        control = args.control_run.resolve()
        old = json.loads((control / "startup-summary.json").read_text())
        for setting in ("direct_poll", "owned_work_trial", "heap_bytes",
                        "rtc_set_trial"):
            if old.get(setting) != startup.get(setting):
                raise RuntimeError(f"control differs in {setting}")
        if bool(old.get("bool_latch_control")) != bool(startup.get("bool_latch_control")):
            raise RuntimeError("control differs in bool_latch_control")
        old_nm = subprocess.run(["arm-none-eabi-nm", str(control / "attempt-0.elf")],
                                cwd=ROOT, check=True, capture_output=True, text=True).stdout
        match = re.search(r"^([0-9a-f]+) [A-Za-z] _ZL2KP$", old_nm, re.M)
        if not match:
            raise RuntimeError("control has no upstream preview-cache symbol")
        old_address = int(old["actual_data_base"], 16) + int(match[1], 16) - \
                      int(old["linked_data_base"], 16)
        old_raw = dump_state(control / "main-direct-third.state",
                             control / "main-direct-third.flash",
                             old_address, old_address + 28,
                             run / "menu-warm-control-KP.bin")
        old_kept = struct.unpack("<7I", old_raw)
        old_count = sum(bool(pointer) for pointer in old_kept)
        if old_count >= report["cached_menu_count"]:
            raise RuntimeError(f"control already cached {old_count} menus")
        report["control_image_sha256"] = hashlib.sha256(
            (control / "attempt-0.bin").read_bytes()).hexdigest()
        report["control_cached_menu_count"] = old_count
    (run / "menu-warm-summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
