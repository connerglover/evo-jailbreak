"""Prove a guest-delivered native write reaches the OS 7.1 launcher dispatch table."""

from __future__ import annotations

import argparse
import hashlib
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import zipfile

from build import ROOT
from validate_shell import checked


PYTHON_SLOT = 0x200A75D8
PYTHON_RECORD = 0x00647E6C
CONICS_RECORD = 0x00672BF4
CONICS_ENTRY = 0x006736D8


def check_firmware(bundle: pathlib.Path) -> None:
    digest = hashlib.sha256(bundle.read_bytes()).hexdigest()
    if digest != "86fe1b026bbea4538511f6b3241b19c77361dfb95259d0105c941a2459953a96":
        raise ValueError(f"launcher offsets require the supplied OS 7.1.0.4421 bundle, got {digest}")
    with zipfile.ZipFile(bundle) as archive:
        package = archive.read("TI84Evo_Package.84pk2")
    # Images 7, 8, and 9 are Python, Conics, and SmartPad in this bundle.
    for offset, expected_id, name, record in (
        (0x3C7E2C, 0xB6, b"Python\0", PYTHON_RECORD),
        (0x3F2BB4, 0xB1, b"Conics\0", CONICS_RECORD),
        (0x3F4350, 0xB8, b"SmartPad\0", 0x00674390),
    ):
        assert int.from_bytes(package[offset:offset + 4], "little") == 0x96F3B83D
        header_size = int.from_bytes(package[offset + 8:offset + 10], "little")
        assert header_size == 0x40
        body = offset + header_size
        assert record == 0x380000 + (body - 0x100000)
        assert int.from_bytes(package[body:body + 4], "little") == expected_id
        name_ptr = int.from_bytes(package[body + 4:body + 8], "little")
        assert package[0x100000 + name_ptr - 0x380000:].startswith(name)
    assert int.from_bytes(package[0x3F2BB4 + 0x48:0x3F2BB4 + 0x4C], "little") == CONICS_ENTRY | 1
    assert int.from_bytes(package[0x3F4350 + 0x48:0x3F4350 + 0x4C], "little") == 0x006743D1


def read_word(cli: str, bundle: pathlib.Path, flash: pathlib.Path,
              state: pathlib.Path, address: int = PYTHON_SLOT) -> tuple[int, str]:
    process = subprocess.Popen(
        [cli, "run", str(bundle), "--flash-file", str(flash),
         "--load-state", str(state), "--gdb", "0"],
        cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    try:
        assert process.stderr is not None
        line = process.stderr.readline()
        port = re.search(r"127\.0\.0\.1:(\d+)", line)
        if not port:
            raise RuntimeError(f"GDB server did not start: {line}")
        report = checked([
            "arm-none-eabi-gdb", "-q", "-batch",
            "-ex", f"target remote 127.0.0.1:{port[1]}",
            "-ex", f"x/wx 0x{address:08x}", "-ex", "detach",
        ], ROOT)
        match = re.search(rf"0x{address:08x}:\s+0x([0-9a-f]+)", report)
        if not match:
            raise RuntimeError(f"could not read launcher slot: {report}")
        return int(match[1], 16), report
    finally:
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emulator", type=pathlib.Path, default=ROOT.parent / "ti84evo-emu")
    parser.add_argument(
        "--bundle", type=pathlib.Path,
        default=ROOT / "info" / "os-archives" / "TI84Evo_Bundle_7.1.0.4421.84b2",
    )
    args = parser.parse_args()
    emulator, bundle = args.emulator.resolve(), args.bundle.resolve()
    if not emulator.is_dir() or not bundle.is_file():
        parser.error("emulator checkout or OS 7.1.0.4421 bundle is missing")
    check_firmware(bundle)
    env = os.environ.copy()
    env["CARGO_TARGET_DIR"] = str(emulator / "target")
    checked(["cargo", "build", "--release", "-p", "evo-cli"], emulator, env)
    checked(["cargo", "build", "--release"], ROOT, env)
    cli = str(emulator / "target" / "release" / "evo-cli.exe")
    sender = str(emulator / "target" / "release" / "evo-jailbreak.exe")
    output = pathlib.Path(tempfile.mkdtemp(prefix="launcher-hook-", dir=ROOT / ".build"))
    program = output / "HOOK.py"
    print(checked([
        sys.executable, str(ROOT / "tools" / "build.py"),
        str(ROOT / "payload" / "hook_probe.c"), "--output", str(program),
    ], ROOT), end="")
    flash = output / "calc.flash"
    sent = output / "sent.state"
    print(checked([cli, "provision", str(bundle), "--flash-file", str(flash)], ROOT), end="")
    print(checked([sender, str(bundle), str(flash), str(program), "HOOK", str(sent)], ROOT), end="")

    def step(label: str, previous: pathlib.Path, keys: str, cycles: int,
             breakpoint: int | None = None) -> tuple[pathlib.Path, str]:
        state = output / f"{label}.state"
        command = [
            cli, "run", str(bundle), "--flash-file", str(flash),
            "--load-state", str(previous), "--keys", keys,
            "--max-cycles", str(cycles), "--save-state", str(state),
            "--screenshot", str(output / f"{label}.png"),
        ]
        if breakpoint is not None:
            command.extend(["--break", f"{breakpoint:x}"])
        result = checked(command, ROOT)
        (output / f"{label}.txt").write_text(result, encoding="utf-8")
        return state, result

    baseline, result = step(
        "baseline", sent, "on wait=300 right right right down down enter wait=300",
        500_000_000, CONICS_ENTRY,
    )
    assert "stop: cycle-limit" in result, "Conics entry was reached before patch"
    value, report = read_word(cli, bundle, flash, baseline)
    (output / "baseline-slot.txt").write_text(report, encoding="utf-8")
    assert value == PYTHON_RECORD, f"unexpected initial Python slot: {value:#x}"

    listing, result = step(
        "listing", sent, "on wait=300 right right right down down enter wait=300",
        450_000_000,
    )
    assert "stop: cycle-limit" in result
    run = output / "run.state"
    trace = checked([
        cli, "run", str(bundle), "--flash-file", str(flash),
        "--load-state", str(listing), "--keys", "enter wait=500",
        "--max-cycles", "180000000", "--save-state", str(run),
        "--screenshot", str(output / "run.png"),
        "--trace-range", "20000000..20180000",
    ], ROOT)
    (output / "native-trace.txt").write_text(trace, encoding="utf-8")
    assert re.search(r"N 20[0-9a-f]{6}: str\.w r2, \[r3, #1496\]", trace)
    assert "stop: cycle-limit" in trace

    home, result = step("exit-prompt", run, "on wait=300", 120_000_000)
    assert "stop: cycle-limit" in result
    home, result = step("home", home, "enter wait=300", 120_000_000)
    assert "stop: cycle-limit" in result
    value, report = read_word(cli, bundle, flash, home)
    (output / "patched-slot.txt").write_text(report, encoding="utf-8")
    assert value == CONICS_RECORD, f"patch did not survive Python exit: {value:#x}"

    _, result = step(
        "dispatch", home, "right right right down down enter wait=300",
        300_000_000, CONICS_ENTRY,
    )
    assert f"stop: breakpoint pc=0x{CONICS_ENTRY:08x}" in result

    reboot = output / "reboot.state"
    result = checked([
        cli, "run", str(bundle), "--flash-file", str(flash),
        "--max-cycles", "1500000000", "--save-state", str(reboot),
    ], ROOT)
    assert "stop: cycle-limit" in result
    value, report = read_word(cli, bundle, flash, reboot)
    (output / "reboot-slot.txt").write_text(report, encoding="utf-8")
    assert value == PYTHON_RECORD, f"patch unexpectedly survived reboot: {value:#x}"
    print(f"verified guest native dispatch patch and reboot reset; evidence: {output}")


if __name__ == "__main__":
    main()
