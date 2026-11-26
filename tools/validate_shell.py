"""Run the bundled shell through guest USB, keypad input, and native traces."""

from __future__ import annotations

import argparse
import os
import pathlib
import re
import subprocess
import tempfile

from build import ROOT


def checked(command: list[str], cwd: pathlib.Path, env: dict[str, str] | None = None) -> str:
    result = subprocess.run(command, cwd=cwd, env=env, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f"{' '.join(command)}\n{result.stdout}\n{result.stderr}")
    return result.stdout


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emulator", type=pathlib.Path, default=ROOT.parent / "ti84evo-emu")
    parser.add_argument(
        "--bundle", type=pathlib.Path,
        default=ROOT / "info" / "os-archives" / "TI84Evo_Bundle_7.1.0.4421.84b2",
    )
    args = parser.parse_args()
    emulator = args.emulator.resolve()
    bundle = args.bundle.resolve()
    if not emulator.is_dir() or not bundle.is_file():
        parser.error("emulator checkout or 7.1.0.4421 bundle is missing")
    target = emulator / "target"
    env = os.environ.copy()
    env["CARGO_TARGET_DIR"] = str(target)
    checked(["cargo", "build", "--release", "-p", "evo-cli"], emulator, env)
    checked(["cargo", "build", "--release"], ROOT, env)
    print(checked(["python", "tools/build_shell.py", "apps.json"], ROOT), end="")
    cli = str(target / "release" / "evo-cli.exe")
    sender = str(target / "release" / "evo-jailbreak.exe")
    evidence = ROOT / "evidence"
    evidence.mkdir(exist_ok=True)
    output = pathlib.Path(tempfile.mkdtemp(prefix="shell-run-", dir=evidence))
    flash = output / "calc.flash"
    sent = output / "sent.state"
    print(checked([cli, "provision", str(bundle), "--flash-file", str(flash)], ROOT), end="")
    print(checked([
        sender, str(bundle), str(flash), str(ROOT / "deliver" / "EVOSHELL.py"),
        "EVOSHELL", str(sent),
    ], ROOT), end="")

    def step(label: str, previous: pathlib.Path, keys: str, cycles: int) -> tuple[pathlib.Path, str]:
        state = output / f"{label}.state"
        screen = output / f"{label}.png"
        trace = checked([
            cli, "run", str(bundle), "--flash-file", str(flash),
            "--load-state", str(previous), "--keys", keys,
            "--max-cycles", str(cycles), "--trace-range", "20000000..20180000",
            "--screenshot", str(screen), "--save-state", str(state),
        ], ROOT)
        (output / f"{label}.trace.txt").write_text(trace, encoding="utf-8")
        if "stop: cycle-limit" not in trace:
            raise RuntimeError(f"{label} stopped unexpectedly: {trace[-500:]}")
        return state, trace

    state, _ = step("menu", sent, "on wait=300 right right right down down enter wait=300 enter wait=600", 650_000_000)
    state, answer = step("answer", state, "enter wait=400", 180_000_000)
    state, assembly = step("asm", state, "down enter wait=400", 180_000_000)
    state, total = step("sum", state, "down enter wait=400", 180_000_000)
    step("exit", state, "clear wait=300", 140_000_000)
    checks = {
        "C app": (answer, r"N 20[0-9a-f]{6}: movs r0, #85"),
        "ASM app": (assembly, r"N 20[0-9a-f]{6}: movs r0, #199"),
        "second C app": (total, r"N 20[0-9a-f]{6}: udiv r0"),
    }
    for name, (trace, pattern) in checks.items():
        if not re.search(pattern, trace):
            raise RuntimeError(f"native instruction missing for {name}")
        print(f"verified {name}")
    print(f"Screenshots, states, and traces: {output}")


if __name__ == "__main__":
    main()
