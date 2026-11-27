"""Audit preexisting guest RAM in an upstream FlowEVO diagnostic image's sections.

Usage: python demo/flowce/audit_main_memory.py .build/flowce/giac-guest-XXXX
This is evidence of address overlap, not proof that a particular OS object is live.
"""

from __future__ import annotations

import pathlib
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)  # Do not shadow stdlib inspect with demo/flowce/inspect.py.

import argparse
import json
import re
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[2]
BUNDLE = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
CLI = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"


def section_symbols(elf: pathlib.Path) -> dict[str, int]:
    result = subprocess.run(["arm-none-eabi-nm", str(elf)], cwd=ROOT,
                            check=True, capture_output=True, text=True)
    symbols = {}
    for name in ("__data_start", "__data_end", "__bss_start", "__bss_end"):
        match = re.search(rf"^([0-9a-f]+) [A-Za-z] {name}$", result.stdout, re.M)
        if not match:
            raise RuntimeError(f"missing {name} in {elf}")
        symbols[name] = int(match[1], 16)
    if not (symbols["__data_start"] <= symbols["__data_end"] <=
            symbols["__bss_start"] <= symbols["__bss_end"]):
        raise RuntimeError(f"unexpected section order: {symbols}")
    return symbols


def dump_state(state: pathlib.Path, flash: pathlib.Path,
               start: int, end: int, output: pathlib.Path) -> bytes:
    process = subprocess.Popen(
        [str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
         "--load-state", str(state), "--gdb", "0"],
        cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert process.stderr is not None
        line = process.stderr.readline()
        port = re.search(r"127\.0\.0\.1:(\d+)", line)
        if not port:
            raise RuntimeError(f"GDB server did not start for {state}: {line}")
        result = subprocess.run(
            ["arm-none-eabi-gdb", "-q", "-batch",
             "-ex", f"target remote 127.0.0.1:{port[1]}",
             "-ex", f"dump binary memory {output} 0x{start:08x} 0x{end:08x}",
             "-ex", "detach"], cwd=ROOT, capture_output=True, text=True)
        if result.returncode:
            raise RuntimeError(f"GDB dump failed: {result.stderr[-1000:]}")
        data = output.read_bytes()
        if len(data) != end - start:
            raise RuntimeError(f"short RAM dump: {len(data)} != {end-start}")
        return data
    finally:
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence_dir", type=pathlib.Path)
    args = parser.parse_args()
    evidence = args.evidence_dir.resolve()
    symbols = section_symbols(evidence / "attempt-1.elf")
    start, end = symbols["__data_start"], symbols["__bss_end"]
    flash = evidence / "attempt-1-pad-4-2.flash"
    before = dump_state(evidence / "home.state", flash, start, end,
                        evidence / "ram-before-main.bin")
    after = dump_state(evidence / "main-direct-third.state", flash, start, end,
                       evidence / "ram-after-main.bin")
    bss_offset = symbols["__bss_start"] - start
    ranges = (("data", 0, symbols["__data_end"] - start),
              ("bss", bss_offset, end - start))
    sections = {}
    for label, lo, hi in ranges:
        occupied = [i for i in range(lo, hi) if before[i]]
        overwritten = [i for i in occupied if before[i] != after[i]]
        sections[label] = {
            "bytes": hi - lo,
            "preexisting_nonzero_bytes": len(occupied),
            "changed_preexisting_bytes": len(overwritten),
            "first_preexisting_addresses": [f"0x{start + i:08x}"
                                            for i in occupied[:16]],
            "first_changed_addresses": [f"0x{start + i:08x}"
                                        for i in overwritten[:16]],
        }
    report = {"diagnostic_only": True,
              "prelaunch_state": "home.state",
              "postlaunch_state": "main-direct-third.state",
              "sections": {name: f"0x{value:08x}" for name, value in symbols.items()},
              "observations": sections,
              "conclusion": "Preexisting guest RAM overlaps the fixed diagnostic sections; ownership and liveness of those bytes are unproven.",
              "physical_hardware": "untested"}
    (evidence / "ram-ownership-summary.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
