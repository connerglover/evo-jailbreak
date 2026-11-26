"""Run the FlowCE graph slice through guest USB and SmartPad native dispatch."""

from __future__ import annotations

import hashlib
import os
import pathlib
import re
import subprocess
import sys
import tempfile

from build import ROOT

sys.path.insert(0, str(ROOT / "tools"))
from validate_launcher_hook import check_firmware, read_word
from validate_shell import checked


BUNDLE = ROOT / "info" / "os-archives" / "TI84Evo_Bundle_7.1.0.4421.84b2"
EMULATOR = ROOT.parent / "ti84evo-emu"


def main() -> None:
    if not BUNDLE.is_file() or not EMULATOR.is_dir():
        raise SystemExit("requires supplied OS 7.1.0.4421 bundle and sibling ti84evo-emu")
    check_firmware(BUNDLE)
    checked([sys.executable, str(ROOT / "demo" / "flowce" / "build_graph_demo.py")], ROOT)
    symbols = subprocess.run(["arm-none-eabi-nm", "-n", str(ROOT / ".build" / "flowce" / "native_graph.elf")],
                             check=True, capture_output=True, text=True).stdout
    match = re.search(r"^(200ab[0-9a-f]{3})\s+t\s+mix16(?:\.[^\r\n]*)?$", symbols, re.MULTILINE)
    if not match:
        raise RuntimeError("FlowCE mix16 missing from native image")
    mix_address = match.group(1)
    env = os.environ.copy()
    env["CARGO_TARGET_DIR"] = str(EMULATOR / "target")
    checked(["cargo", "build", "--release", "-p", "evo-cli"], EMULATOR, env)
    checked(["cargo", "build", "--release", "--bin", "evo-jailbreak",
             "--bin", "send_native"], ROOT, env)
    cli = str(EMULATOR / "target" / "release" / "evo-cli.exe")
    sender = str(EMULATOR / "target" / "release" / "evo-jailbreak.exe")
    native_sender = str(EMULATOR / "target" / "release" / "send_native.exe")
    output = pathlib.Path(tempfile.mkdtemp(prefix="graph-", dir=ROOT / ".build" / "flowce"))
    flash = output / "calc.flash"
    program = ROOT / "deliver" / "FLOWDEMO.py"
    checked([cli, "provision", str(BUNDLE), "--flash-file", str(flash)], ROOT)
    for index in range(1, 5):
        package = ROOT / "deliver" / f"EVAPP{index}.8mp2"
        checked([native_sender, str(BUNDLE), str(flash), str(package),
                 str(output / f"module-{index}.state")], ROOT)
    sent = output / "sent.state"
    checked([sender, str(BUNDLE), str(flash), str(program), "FLOWDEMO", str(sent)], ROOT)

    def step(label: str, previous: pathlib.Path, keys: str, cycles: int,
             trace_range: str | None = None) -> tuple[pathlib.Path, str]:
        state = output / f"{label}.state"
        command = [cli, "run", str(BUNDLE), "--flash-file", str(flash),
                   "--load-state", str(previous), "--keys", keys,
                   "--max-cycles", str(cycles), "--save-state", str(state),
                   "--screenshot", str(output / f"{label}.png")]
        if trace_range:
            command.extend(["--trace-range", trace_range])
        report = checked(command, ROOT)
        (output / f"{label}.txt").write_text(report, encoding="utf-8")
        if "stop: cycle-limit" not in report or "resets: 0" not in report:
            raise RuntimeError(f"guest did not finish {label}: {report[-500:]}")
        return state, report

    def word(state: pathlib.Path, address: int) -> int:
        return read_word(cli, BUNDLE, flash, state, address)[0]

    listing, _ = step("listing", sent,
                      "on wait=300 right right right down down enter wait=300", 450_000_000)
    installed, trace = step("install", listing, "enter wait=500", 180_000_000,
                            "20000000..20180000")
    if not re.search(r"N 20[0-9a-f]{6}: movs r0, #85", trace) or (
            word(installed, 0x200A75E0) != 0x2009C7A0):
        raise RuntimeError("native graph did not install")
    prompt, _ = step("quit-prompt", installed, "on wait=300", 120_000_000)
    home, _ = step("home", prompt, "enter wait=300", 120_000_000)
    graph, trace = step("graph", home,
                        "down down down right right enter wait=300", 300_000_000,
                        "200ab000..200ab800")
    if f"N {mix_address}:" not in trace or "N 200ab000:" not in trace or (
            word(graph, 0x2009C798) != 95):
        raise RuntimeError("FlowCE blend or SmartPad callback did not execute")
    cubic, trace = step("cubic", graph, "down wait=300", 120_000_000,
                        "200ab000..200ab800")
    if word(cubic, 0x2009C7B4) != 1 or f"N {mix_address}:" not in trace:
        raise RuntimeError("Down did not select cubic graph")
    cursor, _ = step("cursor", cubic, "enter wait=300", 120_000_000)
    if word(cursor, 0x2009C7B8) != 1:
        raise RuntimeError("Enter did not advance trace cursor")
    screens = [output / f"{label}.png" for label in ("graph", "cubic", "cursor")]
    hashes = [hashlib.sha256(screen.read_bytes()).digest() for screen in screens]
    if len(set(hashes)) != 3:
        raise RuntimeError("graph, curve and cursor screens did not change")
    home, _ = step("leave", cursor, "yequ wait=300", 120_000_000)
    listing, _ = step("listing-again", home,
                      "right right right down down enter wait=300", 300_000_000)
    cleanup, trace = step("cleanup", listing, "enter wait=500", 180_000_000,
                          "20000000..20180000")
    if not re.search(r"N 20[0-9a-f]{6}: movs r0, #191", trace) or (
            word(cleanup, 0x200A75E0) != 0x00674390):
        raise RuntimeError("SmartPad cleanup failed")
    print(f"verified native FlowCE blend, interactive graph, and cleanup; evidence: {output}")


if __name__ == "__main__":
    main()
