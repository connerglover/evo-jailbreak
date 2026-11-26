"""Package one relocation-free Thumb app as an archived Evo module."""

from __future__ import annotations

import argparse
import pathlib
import re
import subprocess
import sys

from build import ROOT, bytes_literal, compile_payload


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=pathlib.Path)
    parser.add_argument("--slot", type=int, choices=range(1, 10), required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--desc", default="NATIVE APP")
    parser.add_argument("--mpy-cross", type=pathlib.Path, required=True)
    parser.add_argument("--output", type=pathlib.Path)
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Z0-9 ]{1,15}", args.name) or not args.name.strip():
        parser.error("display name must be 1..15 uppercase ASCII letters, digits or spaces")
    if not re.fullmatch(r"[A-Z0-9 ]{1,15}", args.desc) or not args.desc.strip():
        parser.error("description must be 1..15 uppercase ASCII letters, digits or spaces")
    module = f"EVAPP{args.slot}"
    output = args.output or ROOT / "deliver" / f"{module}.8mp2"
    code, _ = compile_payload(args.source.resolve(), ROOT / ".build" / module)
    source = ROOT / ".build" / f"{module}.py"
    source.write_text(
        f"ABI = 1\nNAME = {args.name!r}\nDESC = {args.desc!r}\nCODE = {bytes_literal(code)}\n"
        f"CHECK = {sum(code) & 65535}\n", encoding="ascii",
    )
    subprocess.run([
        sys.executable, str(ROOT / "tools" / "pack_module.py"), str(source),
        "--name", module, "--mpy-cross", str(args.mpy_cross),
        "--output", str(output),
    ], check=True)
    print(f"{module}: {len(code)} native Thumb bytes from {args.source}")


if __name__ == "__main__":
    main()
