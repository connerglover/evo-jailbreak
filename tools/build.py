"""Compile one freestanding Thumb source into a TI-84 Evo Python loader."""

from __future__ import annotations

import argparse
import hashlib
import pathlib
import re
import subprocess


ROOT = pathlib.Path(__file__).resolve().parents[1]
MAX_PAYLOAD_BYTES = 32 * 1024  # Emulator-validated contiguous Thumb allocation.


def run(*args: str) -> str:
    result = subprocess.run(args, check=True, capture_output=True, text=True)
    return result.stdout


def compile_payload(source: pathlib.Path, scratch: pathlib.Path,
                    defines: tuple[str, ...] = ()) -> tuple[bytes, str]:
    """Return relocation-free Thumb .text and its disassembly."""
    if source.suffix.lower() not in (".c", ".s"):
        raise ValueError("source must be .c or .S")
    scratch.mkdir(parents=True, exist_ok=True)
    obj = scratch / "payload.o"
    binary = scratch / "payload.bin"
    run(
        "arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-Os",
        "-ffreestanding", "-fno-builtin", "-fno-stack-protector",
        "-fno-unwind-tables", "-fno-asynchronous-unwind-tables",
        *(f"-D{define}" for define in defines),
        "-I", str(ROOT / "sdk"), "-c",
        str(source), "-o", str(obj),
    )
    sections = run("arm-none-eabi-readelf", "-S", str(obj))
    if not re.search(r"\] \.text\s+PROGBITS", sections):
        raise ValueError("object has no .text section")
    relocations = run("arm-none-eabi-readelf", "-r", str(obj))
    if "There are no relocations in this file." not in relocations:
        raise ValueError("payload needs relocations; use self-contained position-independent code")
    symbols = run("arm-none-eabi-nm", "--defined-only", str(obj))
    if not re.search(r"^00000000\s+[Tt]\s+evo_entry$", symbols, re.MULTILINE):
        raise ValueError("evo_entry must be the first function in .text")
    run("arm-none-eabi-objcopy", "-j", ".text", "-O", "binary", str(obj), str(binary))
    payload = binary.read_bytes()
    if not payload or len(payload) > MAX_PAYLOAD_BYTES:
        raise ValueError(f".text must be 1..{MAX_PAYLOAD_BYTES} bytes")
    return payload, run("arm-none-eabi-objdump", "-d", str(obj))


def bytes_literal(payload: bytes) -> str:
    return "b'" + "".join(f"\\x{b:02x}" for b in payload) + "'"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=pathlib.Path, help="one .c or .S source file")
    parser.add_argument("--output", type=pathlib.Path, default=ROOT / "deliver" / "NATIVE.py")
    args = parser.parse_args()
    out_dir = args.output.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        payload, disassembly = compile_payload(args.source, out_dir)
    except ValueError as exc:
        parser.error(str(exc))
    template = (ROOT / "loader" / "template.py").read_text(encoding="utf-8")
    args.output.write_text(template.replace("__PAYLOAD_BYTES__", bytes_literal(payload)), encoding="utf-8")
    print(f"{args.output}: {len(payload)} bytes, SHA-256 {hashlib.sha256(payload).hexdigest()}")
    print(disassembly)


if __name__ == "__main__":
    main()
