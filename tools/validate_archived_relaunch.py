"""Cold-boot an archived NATIVE loader, restore it to RAM, and run Thumb code.

This tests manual post-reset recovery on disposable emulator flash. It does not
claim automatic execution or a hardware result.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

from audit_launcher_registry import ROOT, audit


RESULT_SHA256 = "a96148845cd47dbb03317ef7f0de2bccd6b5558bf2a74d35adc970783fbdad0a"
KEYS = (
    "wait=2500 right right right down down enter wait=300 "
    "graph 5 enter wait=300 2nd toggle 2 "
    + " ".join(["down"] * 10)
    + " enter enter wait=300 on wait=4500 on wait=300 "
    "right right right down down enter wait=300 enter wait=900"
)


def run(path: Path, *command: str) -> str:
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=120)
    report = result.stdout + result.stderr
    path.write_text(report, encoding="utf-8")
    if result.returncode:
        raise RuntimeError(f"{command[0]} exited {result.returncode}: {report[-500:]}")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, default=ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--target", type=Path, default=ROOT.parent / "ti84evo-emu/target/release")
    args = parser.parse_args()
    bundle, target = args.bundle.resolve(), args.target.resolve()
    audit(bundle)
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    for binary in (cli, sender):
        if not binary.is_file():
            parser.error(f"missing emulator tool: {binary}")

    output_root = ROOT / ".build"
    output_root.mkdir(exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix="archive-relaunch-", dir=output_root))
    flash = output / "calc.flash"
    program = ROOT / "deliver/NATIVE.py"
    run(output / "provision.txt", str(cli), "provision", str(bundle), "--flash-file", str(flash))
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(program), "NATIVE", str(output / "sent.state"), "--archive")
    source = program.read_bytes()
    raw = flash.read_bytes()
    if raw[:8] != b"EVOFLASH" or raw.count(source) != 1:
        raise RuntimeError("archived NATIVE source was not stored exactly once in flash")

    # Start from nonvolatile flash alone. The sent RAM state is deliberately not loaded.
    screenshot = output / "relaunch.png"
    trace = run(output / "relaunch-trace.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--keys", KEYS,
        "--max-cycles", "2500000000", "--trace-range", "20000000..20180000",
        "--screenshot", str(screenshot))
    payload_hit = re.search(r"N (20[0-9a-f]{6}): movs r0, #85", trace)
    if (not payload_hit or "resets: 0" not in trace or "stop: cycle-limit" not in trace
            or hashlib.sha256(screenshot.read_bytes()).hexdigest() != RESULT_SHA256):
        raise RuntimeError("archived NATIVE did not relaunch as native Thumb after cold boot")
    result = {"archive_source_survived_reset": True,
              "restored_to_ram_through_memory_manager": True,
              "native_42_after_cold_boot": True,
              "payload_pc": f"0x{payload_hit[1]}",
              "host_transfer_after_cold_boot": False,
              "automatic_boot_execution": False,
              "evidence_dir": str(output),
              "scope": "manual restore and relaunch in emulator; no physical hardware test"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
