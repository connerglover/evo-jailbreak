"""Exercise a FlowCE source routine through the Evo guest USB/native path."""

from __future__ import annotations

import os
import pathlib
import re
import subprocess
import tempfile

import build


ROOT = build.ROOT
EMULATOR = ROOT.parent / "ti84evo-emu"
BUNDLE = ROOT / "info" / "os-archives" / "TI84Evo_Bundle_7.1.0.4421.84b2"


def checked(command: list[str], cwd: pathlib.Path, env: dict[str, str] | None = None) -> str:
    result = subprocess.run(command, cwd=cwd, env=env, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f"{' '.join(command)}\n{result.stdout}\n{result.stderr}")
    return result.stdout


def main() -> None:
    if not EMULATOR.is_dir() or not BUNDLE.is_file():
        raise SystemExit("requires sibling ../ti84evo-emu and supplied 7.1.0.4421 bundle")
    build.main()
    env = os.environ.copy()
    env["CARGO_TARGET_DIR"] = str(EMULATOR / "target")
    checked(["cargo", "build", "--release", "-p", "evo-cli"], EMULATOR, env)
    checked(["cargo", "build", "--release"], ROOT, env)
    output = pathlib.Path(tempfile.mkdtemp(prefix="run-", dir=build.OUTPUT))
    cli = str(EMULATOR / "target" / "release" / "evo-cli.exe")
    sender = str(EMULATOR / "target" / "release" / "evo-jailbreak.exe")
    flash = output / "calc.flash"
    state = output / "sent.state"
    screen = output / "screen.png"
    print(checked([cli, "provision", str(BUNDLE), "--flash-file", str(flash)], ROOT), end="")
    print(checked([
        sender, str(BUNDLE), str(flash), str(build.OUTPUT / "FLOWMIX.py"),
        "FLOWMIX", str(state),
    ], ROOT), end="")
    trace = checked([
        cli, "run", str(BUNDLE), "--flash-file", str(flash),
        "--load-state", str(state),
        "--keys", "on wait=300 right right right down down enter wait=300 enter wait=900",
        "--max-cycles", "650000000", "--trace-range", "20000000..20180000",
        "--screenshot", str(screen),
    ], ROOT)
    (output / "trace.txt").write_text(trace, encoding="utf-8")
    for instruction in ("ubfx", "muls", "orr.w"):
        if not re.search(rf"N 20[0-9a-f]{{6}}: {re.escape(instruction)}", trace):
            raise RuntimeError(f"guest SRAM trace did not execute {instruction}")
    if "stop: cycle-limit" not in trace:
        raise RuntimeError("guest did not return to its idle loop")
    print(f"verified FlowCE mix16 Thumb instructions; screenshot and trace: {output}")


if __name__ == "__main__":
    main()
