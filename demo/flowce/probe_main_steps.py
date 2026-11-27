"""Replay pinned FlowCE derivative and integral steps through guest SmartPad.

Run after the guarded --main-direct probe. This is an emulator-only image with
address-fixed code and unowned diagnostic RAM, not a hardware package.
"""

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

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT, dump_state

EVIDENCE = ROOT / "demo/flowce/evidence"
RAM_START, RAM_END = 0x20090000, 0x20110000


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def guest(run: pathlib.Path, flash: pathlib.Path, label: str,
          previous: pathlib.Path, keys: str, cycles: int,
          trace: str | None = None) -> pathlib.Path:
    state = run / f"steps-{label}.state"
    screenshot = run / f"steps-{label}.png"
    command = [str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
               "--load-state", str(previous), "--keys", keys,
               "--screenshot", str(screenshot), "--save-state", str(state),
               "--max-cycles", str(cycles)]
    if trace:
        command += ["--trace-range", trace]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    output = result.stdout + result.stderr
    (run / f"steps-{label}.log").write_text(output, encoding="utf-8")
    if result.returncode or "resets: 0 (" not in output or not screenshot.is_file():
        raise RuntimeError(f"guest failed during {label}: {output[-800:]}")
    return state


def symbols(elf: pathlib.Path) -> dict[str, int]:
    output = subprocess.run(["arm-none-eabi-nm", str(elf)], cwd=ROOT,
                            capture_output=True, text=True, check=True).stdout
    result = {}
    for name in ("Last_Line", "Line", "_Z11focus_stepsPKcS0_"):
        match = re.search(rf"^([0-9a-f]+) [A-Za-z] {re.escape(name)}$", output, re.M)
        if not match:
            raise RuntimeError(f"missing pinned upstream symbol: {name}")
        result[name] = int(match[1], 16)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.evidence_dir.resolve()
    source_flash = run / "main-direct-third.flash"
    source_state = run / "main-direct-third.state"
    if not source_flash.is_file() or not source_state.is_file():
        raise RuntimeError("run EVO_MAIN_ARCHIVE_FILE_TRIAL=1 main-direct probe first")
    flash = run / "steps-power-rule.flash"
    shutil.copyfile(source_flash, flash)
    names = symbols(run / "attempt-1.elf")

    answer = guest(run, flash, "derivative-answer", source_state,
                   "xton square enter wait=300 window right right enter wait=300 "
                   "enter wait=500", 900_000_000)
    ram = dump_state(answer, flash, RAM_START, RAM_END, run / "steps-answer-ram.bin")

    def word(address: int) -> int:
        if not RAM_START <= address <= RAM_END - 4:
            raise RuntimeError(f"pointer outside diagnostic RAM: 0x{address:08x}")
        return struct.unpack_from("<I", ram, address - RAM_START)[0]

    count, base = word(names["Last_Line"]), word(names["Line"])
    if count != 10:
        raise RuntimeError(f"unexpected upstream console row count: {count}")
    rows = []
    for index in range(count):
        pointer = word(base + 16 * index)
        offset = pointer - RAM_START
        if not 0 <= offset < len(ram) - 64:
            raise RuntimeError(f"console row {index} outside diagnostic heap")
        rows.append(ram[offset:offset + 64].split(b"\0", 1)[0].decode("latin1"))
    if rows[-4:] != ["X^(2)", "X^2", "diff(ans(),X)", "2*X"]:
        raise RuntimeError(f"upstream derivative answer differs: {rows[-4:]}")

    entry = names["_Z11focus_stepsPKcS0_"]
    screen = guest(run, flash, "power-rule", answer, "enter wait=700",
                   1_200_000_000, f"{entry:08x}..{entry + 4:08x}")
    trace = (run / "steps-power-rule.log").read_text(encoding="utf-8")
    if f"N {entry:08x}:" not in trace:
        raise RuntimeError("original focus_steps() instructions were not traced")
    final = guest(run, flash, "answer-part", screen, "right wait=300", 300_000_000)
    returned = guest(run, flash, "return", final, "enter wait=300", 300_000_000)
    for label, reference in (("power-rule", "flowevo-steps-power-rule.png"),
                             ("answer-part", "flowevo-steps-answer.png"),
                             ("return", "flowevo-steps-return.png")):
        if sha256(run / f"steps-{label}.png") != sha256(EVIDENCE / reference):
            raise RuntimeError(f"{label} screenshot differs from the checked guest reference")
    final_ram = dump_state(returned, flash, 0x2009c7b8, 0x200a75e4,
                           run / "steps-return-hook.bin")
    if (struct.unpack_from("<I", final_ram, 0)[0] != 0x4d41494e or
            struct.unpack_from("<I", final_ram, 0x200a75e0 - 0x2009c7b8)[0] !=
            0x2009c7a0):
        raise RuntimeError("SmartPad hook/lifecycle did not survive steps navigation")

    integral_flash = run / "steps-integral.flash"
    shutil.copyfile(source_flash, integral_flash)
    integral_form = guest(run, integral_flash, "integral-form", source_state,
                          "xton square enter wait=300 window enter wait=300",
                          800_000_000)
    integral_answer = guest(run, integral_flash, "integral-answer", integral_form,
                            "enter wait=300", 800_000_000)
    integral_rule = guest(run, integral_flash, "integral-power-rule",
                          integral_answer, "enter wait=300", 800_000_000,
                          f"{entry:08x}..{entry + 4:08x}")
    if f"N {entry:08x}:" not in (run / "steps-integral-power-rule.log").read_text():
        raise RuntimeError("original focus_steps() did not run for the integral")
    integral_final = guest(run, integral_flash, "integral-final", integral_rule,
                           "right wait=300", 400_000_000)
    integral_return = guest(run, integral_flash, "integral-return", integral_final,
                            "enter wait=300", 400_000_000)
    for label, reference in (("integral-answer", "flowevo-integral-answer.png"),
                             ("integral-power-rule", "flowevo-integral-power-rule.png"),
                             ("integral-final", "flowevo-integral-final.png"),
                             ("integral-return", "flowevo-integral-return.png")):
        if sha256(run / f"steps-{label}.png") != sha256(EVIDENCE / reference):
            raise RuntimeError(f"{label} screenshot differs from the checked guest reference")
    integral_ram = dump_state(integral_return, integral_flash, 0x2009c7b8,
                              0x200a75e4, run / "steps-integral-return-hook.bin")
    if (struct.unpack_from("<I", integral_ram, 0)[0] != 0x4d41494e or
            struct.unpack_from("<I", integral_ram,
                               0x200a75e0 - 0x2009c7b8)[0] != 0x2009c7a0):
        raise RuntimeError("SmartPad hook did not survive integral steps")
    report = {"diagnostic_only": True, "os_version": "7.1.0.4421",
              "upstream_derivative_history": rows[-4:],
              "native_focus_steps_traced": True,
              "power_rule_screen_matches": True, "answer_part_matches": True,
              "enter_returned_to_answer": True, "smartpad_hook_survived": True,
              "integral_answer_matches": True,
              "integral_power_rule_traced": True,
              "integral_final_matches": True,
              "integral_returned_to_answer": True,
              "integral_hook_survived": True,
              "aircr_resets": 0, "hardware_ready": False,
              "evidence_dir": str(run)}
    (run / "steps-summary.json").write_text(json.dumps(report, indent=2) + "\n",
                                            encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
