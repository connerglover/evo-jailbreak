"""Build the native SmartPad shell that loads archived EVAPP modules."""

from __future__ import annotations

import argparse
import hashlib
import pathlib
import re
import subprocess

from build import ROOT, bytes_literal, compile_payload


def run(*args: str) -> str:
    return subprocess.run(args, cwd=ROOT, check=True, capture_output=True, text=True).stdout


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=pathlib.Path, default=ROOT / "deliver" / "MODSHEL.py")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9]{0,7}", args.output.stem):
        parser.error("output stem must be a calculator program name of 1..8 characters")
    scratch = ROOT / ".build"
    scratch.mkdir(exist_ok=True)
    obj = scratch / "module_shell.o"
    elf = scratch / "module_shell.elf"
    binary = scratch / "module_shell.bin"
    run("arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-Os", "-DDYNAMIC_APPS",
        "-ffreestanding", "-fno-builtin", "-fno-stack-protector",
        "-fno-unwind-tables", "-fno-asynchronous-unwind-tables",
        "-ffunction-sections", "-fdata-sections", "-c",
        str(ROOT / "payload" / "home_shell.c"), "-o", str(obj))
    run("arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-nostdlib",
        "-Wl,--gc-sections", "-T", str(ROOT / "tools" / "home_shell.ld"),
        str(obj), "-o", str(elf))
    symbols = run("arm-none-eabi-nm", "-n", str(elf))
    if not re.search(r"^200ab000\s+T\s+shell_event$", symbols, re.MULTILINE):
        raise RuntimeError("shell entry is not at arena start")
    sections = run("arm-none-eabi-readelf", "-SW", str(elf))
    alloc = [line for line in sections.splitlines()
             if re.match(r"\s*\[\s*\d+\]", line) and re.search(r"\bA[XW]?\b", line)]
    if len(alloc) != 1 or ".text" not in alloc[0]:
        raise RuntimeError(f"unexpected loadable sections: {alloc}")
    run("arm-none-eabi-objcopy", "-O", "binary", "-j", ".text", str(elf), str(binary))
    shell = binary.read_bytes()
    if not 0 < len(shell) < 0xe80 - 4:
        raise RuntimeError(f"native shell exceeds code area: {len(shell)}")
    installer, _ = compile_payload(ROOT / "payload" / "module_shell_installer.S",
                                   scratch / "module-installer")
    template = (ROOT / "loader" / "module_shell_template.py").read_text(encoding="ascii")
    output = template.replace("__SHELL_BYTES__", bytes_literal(shell)).replace(
        "__PAYLOAD_BYTES__", bytes_literal(installer))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(output, encoding="ascii")
    print(f"native shell: {len(shell)} bytes, SHA-256 {hashlib.sha256(shell).hexdigest()}")
    print(f"native installer: {len(installer)} bytes, SHA-256 {hashlib.sha256(installer).hexdigest()}")
    print(f"transfer file: {args.output}, {args.output.stat().st_size} bytes")


if __name__ == "__main__":
    main()
