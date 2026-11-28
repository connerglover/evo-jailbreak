"""Check stock and altered OS/app images at the Evo 7.1 cold-boot gate.

This deliberately changes disposable emulator flash copies. It never writes
the supplied bundle or a connected calculator.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

if sys.path and Path(sys.path[0]).resolve() == Path(__file__).resolve().parent:
    sys.path.pop(0)  # The adjacent inspect.py must not shadow Python's stdlib.

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from audit_launcher_registry import audit


DEFAULT_BUNDLE = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
DEFAULT_CLI = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
FLASH_HEADER = 16
MUTATIONS = {"os": 0x00500000, "smartpad": 0x00674700}


def run(command: list[str], output: Path) -> str:
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    report = result.stdout + result.stderr
    output.write_text(report, encoding="utf-8")
    if result.returncode:
        raise RuntimeError(f"{command[0]} exited {result.returncode}: {report[-600:]}")
    return report


def change_one_byte(source: Path, target: Path, flash_offset: int) -> dict:
    shutil.copyfile(source, target)
    raw = bytearray(target.read_bytes())
    if raw[:8] != b"EVOFLASH" or len(raw) < FLASH_HEADER + 0x01000000:
        raise ValueError("unexpected emulator flash format")
    at = FLASH_HEADER + flash_offset
    original = raw[at]
    raw[at] ^= 1
    target.write_bytes(raw)
    return {"flash_offset": f"0x{flash_offset:08x}",
            "old_byte": f"0x{original:02x}", "new_byte": f"0x{raw[at]:02x}"}


def watch_boot_table_copy(cli: Path, bundle: Path, stock: Path, out: Path) -> dict:
    flash = out / "watch.evoflash"
    shutil.copyfile(stock, flash)
    previous = None
    reports = []
    for index in (1, 2):
        state = out / f"slot-write-{index}.state"
        command = [str(cli), "run", str(bundle), "--flash-file", str(flash)]
        if previous is not None:
            command += ["--load-state", str(previous)]
        command += ["--max-cycles", "700000000", "--watch-write", "200a75e0",
                    "--save-state", str(state)]
        report = run(command, out / f"slot-write-{index}.txt")
        if "stop: watchpoint pc=0x0047d112" not in report:
            raise RuntimeError(f"unexpected launcher table write {index}: {report}")
        reports.append(report.strip().splitlines()[0])
        previous = state

    process = subprocess.Popen(
        [str(cli), "run", str(bundle), "--flash-file", str(flash),
         "--load-state", str(previous), "--gdb", "0"],
        cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert process.stderr is not None
        line = process.stderr.readline()
        match = re.search(r"127\.0\.0\.1:(\d+)", line)
        if not match:
            raise RuntimeError(f"GDB stub did not start: {line}")
        gdb = subprocess.run(
            ["arm-none-eabi-gdb", "-q", "-batch", "-ex",
             f"target remote 127.0.0.1:{match[1]}",
             "-ex", "info registers r0 r1 r6 pc",
             "-ex", "x/8bx 0x200a75dc", "-ex", "detach"],
            cwd=ROOT, capture_output=True, text=True, timeout=20)
        (out / "slot-copy-registers.txt").write_text(
            gdb.stdout + gdb.stderr, encoding="utf-8")
        if gdb.returncode:
            raise RuntimeError(f"GDB failed: {gdb.stderr}")
        registers = {key: int(value, 16) for key, value in
                     re.findall(r"^(r0|r1|r6|pc)\s+0x([0-9a-f]+)", gdb.stdout, re.M)}
        if registers != {"r0": 0x00613324, "r1": 0x200A75E2,
                         "r6": 0x43, "pc": 0x0047D116}:
            raise RuntimeError(f"unexpected boot copy registers: {registers}")
    finally:
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
    return {"watchpoints": reports,
            "after_second_byte_registers": {key: f"0x{value:08x}"
                                            for key, value in registers.items()},
            "source": "firmware app-record list at 0x00613322",
            "destination": "SmartPad launcher slot at 0x200a75e0"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, default=DEFAULT_BUNDLE)
    parser.add_argument("--cli", type=Path, default=DEFAULT_CLI)
    args = parser.parse_args()
    bundle, cli = args.bundle.resolve(), args.cli.resolve()
    audit(bundle)
    if not cli.is_file():
        parser.error(f"build the sibling emulator first: {cli}")
    out = Path(tempfile.mkdtemp(prefix="app-install-boundary-", dir=ROOT / ".build"))
    stock = out / "stock.evoflash"
    run([str(cli), "provision", str(bundle), "--flash-file", str(stock)],
        out / "provision.txt")
    original_sha = hashlib.sha256(stock.read_bytes()).hexdigest()
    copies = {"stock": stock}
    mutations = {}
    for name, address in MUTATIONS.items():
        target = out / f"changed-{name}.evoflash"
        mutations[name] = change_one_byte(stock, target, address)
        copies[name] = target
    boot_copy = watch_boot_table_copy(cli, bundle, stock, out)

    screens = {}
    screenshot_hashes = {}
    for name, flash in copies.items():
        screenshot = out / f"boot-{name}.png"
        report = run([str(cli), "run", str(bundle), "--flash-file", str(flash),
                      "--max-cycles", "700000000", "--screenshot", str(screenshot)],
                     out / f"boot-{name}.txt")
        if "stop: cycle-limit" not in report or "resets: 0" not in report:
            raise RuntimeError(f"unexpected boot result for {name}: {report[-400:]}")
        with Image.open(screenshot) as image:
            screens[name] = image.convert("RGB").getpixel((0, 0))
        screenshot_hashes[name] = hashlib.sha256(screenshot.read_bytes()).hexdigest()
    if screens["stock"] == (0, 0, 0) or any(
            screens[name] != (0, 0, 0) for name in MUTATIONS):
        raise RuntimeError(f"stock/invalid-image screens differ from expectation: {screens}")
    if (screenshot_hashes["os"] != screenshot_hashes["smartpad"] or
            screenshot_hashes["stock"] == screenshot_hashes["os"]):
        raise RuntimeError(f"expected identical install screens: {screenshot_hashes}")
    summary = {
        "bundle_sha256": audit(bundle)["bundle_sha256"],
        "provisioned_flash_sha256_before_boot": original_sha,
        "cold_boot_stock_reached_home": True,
        "cold_boot_changed_os_reached_install_screen": True,
        "cold_boot_changed_smartpad_reached_install_screen": True,
        "zero_aircr_resets_each": True,
        "mutations": mutations,
        "boot_copy": boot_copy,
        "screenshot_top_left_rgb": {name: list(rgb) for name, rgb in screens.items()},
        "screenshot_sha256": screenshot_hashes,
        "evidence_dir": str(out),
        "scope": "emulator flash copies only; not a guest USB or hardware installer",
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
