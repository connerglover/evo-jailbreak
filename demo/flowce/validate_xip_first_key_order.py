"""Compare the firmware keypad IRQ and FlowEVO's first input return in the guest."""

from __future__ import annotations

import pathlib
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import argparse
import hashlib
import json
import re
import shutil
import subprocess

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT
from demo.flowce.validate_xip_archive_session import checked
from demo.flowce.validate_xip_on_irq import symbol

IRQ13_ENTRY = 0x0010E05C
IMAGE_SHA256 = "a865bcc56d9e6b6d955708f2da7a6a09c284c83bbde9cda8d08c477740aa2871"


def registers(state: pathlib.Path, flash: pathlib.Path,
              addresses: dict[str, int], log: pathlib.Path) -> dict[str, int]:
    server = subprocess.Popen([str(CLI), "run", str(BUNDLE), "--flash-file",
                               str(flash), "--load-state", str(state), "--gdb", "0"],
                              cwd=ROOT, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True)
    try:
        assert server.stderr is not None
        first = server.stderr.readline()
        match = re.search(r"127\.0\.0\.1:(\d+)", first)
        if not match:
            raise RuntimeError(f"GDB server did not start: {first}")
        commands = [f"target remote 127.0.0.1:{match[1]}",
                    "info registers pc sp lr r9 msp psp"]
        commands += [f"x/wx 0x{address:08x}" for address in addresses.values()]
        commands.append("detach")
        command = ["arm-none-eabi-gdb", "-q", "-batch"]
        for item in commands:
            command += ["-ex", item]
        result = subprocess.run(command, cwd=ROOT, capture_output=True,
                                text=True, timeout=30)
        output = result.stdout + result.stderr
        log.write_text(output, encoding="utf-8")
        if result.returncode:
            raise RuntimeError(f"GDB register read failed: {output[-800:]}")
        values = {name: int(value, 16) for name, value in
                  re.findall(r"^(pc|sp|lr|r9|msp|psp)\s+0x([0-9a-f]+)",
                             result.stdout, re.M)}
        for name, address in addresses.items():
            word = re.search(rf"^0x{address:08x}:\s+0x([0-9a-f]+)",
                             result.stdout, re.M)
            if not word:
                raise RuntimeError(f"missing {name} at {address:#x}: {output[-800:]}")
            values[name] = int(word[1], 16)
        return values
    finally:
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    image = (run / "attempt-0.bin").read_bytes()
    image_hash = hashlib.sha256(image).hexdigest()
    if (image_hash != IMAGE_SHA256 or not startup.get("direct_poll") or
            not startup.get("owned_work_trial") or
            not startup.get("xip_scan_trial") or startup.get("heap_bytes") != 200000):
        raise RuntimeError("requires the current 200 KB OS-owned XIP image")
    elf = run / "attempt-0.elf"
    data_base = int(startup["actual_data_base"], 16)
    linked_data = int(startup["linked_data_base"], 16)
    return_address = data_base + symbol(elf, "evo_input_returns") - linked_data
    last_code_address = data_base + symbol(elf, "evo_input_last_code") - linked_data
    allocation_bytes = (symbol(elf, "__bss_end") - linked_data +
                        76800 + startup["heap_bytes"] + 32768)
    stack_end = data_base + allocation_bytes
    stack_start = stack_end - 32768
    out = run / "first-key-order"
    out.mkdir(exist_ok=True)
    flash = out / "first-key-order.flash"
    shutil.copyfile(run / "main-direct-before-first.flash", flash)
    source = run / "startup-progress-0.state"
    common = [str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
              "--load-state", str(source), "--keys", "5",
              "--max-cycles", "100000000"]
    irq_state = out / "irq-entry.state"
    irq_log = checked(common + ["--break", f"{IRQ13_ENTRY:08x}",
                                "--save-state", str(irq_state)],
                      out / "irq-entry.log")
    irq_match = re.search(r"stop: breakpoint pc=0x0010e05c cycles=(\d+)", irq_log)
    if not irq_match:
        raise RuntimeError("firmware matrix IRQ entry not reached")
    irq = registers(irq_state, flash, {"descriptor": 0x2009B21C},
                    out / "irq-entry.gdb.txt")

    return_state = out / "first-return.state"
    return_log = checked(common + ["--watch-write", f"{return_address:08x}",
                                   "--save-state", str(return_state)],
                         out / "first-return.log")
    return_match = re.search(
        rf"stop: watchpoint pc=0x[0-9a-f]+ cycles=(\d+) "
        rf"addr=0x{return_address:08x} dir=Write value=0x00000001",
        return_log)
    if not return_match:
        raise RuntimeError("FlowEVO first input return was not recorded")
    returned = registers(return_state, flash,
                         {"descriptor": 0x2009B21C,
                          "last_code": last_code_address,
                          "input_returns": return_address},
                         out / "first-return.gdb.txt")
    irq_cycle, return_cycle = int(irq_match[1]), int(return_match[1])
    if not (irq_cycle < return_cycle and
            irq["pc"] == IRQ13_ENTRY and irq["sp"] == irq["msp"] and
            stack_start <= irq["psp"] < stack_end and
            returned["sp"] == returned["psp"] and
            stack_start <= returned["sp"] < stack_end and
            irq["msp"] == returned["msp"] and
            irq["r9"] == returned["r9"] == data_base and
            irq["descriptor"] == returned["descriptor"] == data_base - 8 and
            returned["last_code"] == 0x35 and
            returned["input_returns"] == 1):
        raise RuntimeError(f"first-key IRQ/return state differs: {irq}, {returned}")
    archived = int(startup["archive_address"], 16)
    if flash.read_bytes()[archived + 16:archived + 16 + len(image)] != image:
        raise RuntimeError("first-key replay changed executable Archive image")
    report = {
        "firmware_version": "7.1.0.4421", "physical_hardware_tested": False,
        "image_sha256": image_hash, "key": "5",
        "firmware_matrix_irq_entry": f"0x{IRQ13_ENTRY:08x}",
        "irq_cycle": irq_cycle, "first_input_return_cycle": return_cycle,
        "irq_before_input_return_cycles": return_cycle - irq_cycle,
        "irq_msp": f"0x{irq['msp']:08x}",
        "flowevo_psp_at_irq": f"0x{irq['psp']:08x}",
        "flowevo_psp_at_return": f"0x{returned['psp']:08x}",
        "os_allocation_stack_range": [f"0x{stack_start:08x}",
                                      f"0x{stack_end:08x}"],
        "descriptor_header": f"0x{irq['descriptor']:08x}",
        "returned_key_code": f"0x{returned['last_code']:02x}",
        "input_returns": returned["input_returns"],
        "guest_reset_count": 0,
    }
    (out / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
