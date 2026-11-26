"""Exercise a 32 KiB Thumb payload through the graphical shell and guest USB."""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import sys
import tempfile

from build import MAX_PAYLOAD_BYTES, ROOT
from validate_shell import checked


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

    build_dir = ROOT / ".build"
    build_dir.mkdir(exist_ok=True)
    output = pathlib.Path(tempfile.mkdtemp(prefix="large-run-", dir=build_dir))
    manifest = output / "apps.json"
    manifest.write_text(json.dumps({"apps": [{
        "name": "Long jump", "source": str(ROOT / "payload" / "long_jump.S"),
    }]}), encoding="utf-8")
    program = output / "LONGSH.py"
    print(checked([
        sys.executable, str(ROOT / "tools" / "build_shell.py"), str(manifest),
        "--output", str(program),
    ], ROOT), end="")
    binary = ROOT / ".build" / "app1" / "payload.bin"
    if binary.stat().st_size != MAX_PAYLOAD_BYTES:
        raise RuntimeError(f"expected {MAX_PAYLOAD_BYTES} Thumb bytes")

    cli = str(target / "release" / "evo-cli.exe")
    sender = str(target / "release" / "evo-jailbreak.exe")
    flash = output / "calc.flash"
    sent = output / "sent.state"
    menu = output / "menu.state"
    print(checked([cli, "provision", str(bundle), "--flash-file", str(flash)], ROOT), end="")
    print(checked([sender, str(bundle), str(flash), str(program), "LONGSH", str(sent)], ROOT), end="")
    checked([
        cli, "run", str(bundle), "--flash-file", str(flash),
        "--load-state", str(sent),
        "--keys", "on wait=300 right right right down down enter wait=300 enter wait=900",
        "--max-cycles", "650000000", "--save-state", str(menu),
        "--screenshot", str(output / "menu.png"),
    ], ROOT)
    trace = checked([
        cli, "run", str(bundle), "--flash-file", str(flash),
        "--load-state", str(menu), "--keys", "enter wait=500",
        "--max-cycles", "200000000", "--trace-range", "20000000..20180000",
        "--screenshot", str(output / "result.png"),
    ], ROOT)
    (output / "trace.txt").write_text(trace, encoding="utf-8")
    branch = re.search(r"N (20[0-9a-f]{6}): b\.w 0x(20[0-9a-f]{6})", trace)
    if not branch or int(branch[2], 16) - int(branch[1], 16) != 0x7FFC:
        raise RuntimeError("32 KiB payload did not branch to its far end")
    if not re.search(rf"N {branch[2]}: movs r0, #85", trace):
        raise RuntimeError("far-end Thumb instructions did not execute")
    print(f"verified 32 KiB guest Thumb payload; evidence: {output}")


if __name__ == "__main__":
    main()
