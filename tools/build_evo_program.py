"""Build and inspect an EVOP v1 program container.

This is a host format and compiler tool. The persistent runner has only been
validated in the emulator; it is not yet installed on the owner's calculator.
"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import re
import struct
import subprocess
import zlib

from build import ROOT, compile_payload


MAGIC = b"EVOP"
VERSION = 1
HEADER = struct.Struct("<4sHHIIIIII")
LOAD_ADDRESS = 0x20173000


def compile_linked(source: Path | list[Path], scratch: Path) -> bytes:
    """Link Thumb code and data at the runner's fixed RAM address."""
    sources = [source] if isinstance(source, Path) else list(source)
    if not 1 <= len(sources) <= 32 or len(set(sources)) != len(sources):
        raise ValueError("linked EVOP needs 1..32 distinct source files")
    if any(not isinstance(path, Path) for path in sources):
        raise ValueError("linked EVOP sources must be paths")
    if any(path.suffix.lower() not in (".c", ".s") for path in sources):
        raise ValueError("sources must be .c or .S")
    scratch.mkdir(parents=True, exist_ok=True)
    elf, binary = (scratch / name for name in ("program.elf", "program.bin"))

    def tool(*argv: str) -> str:
        result = subprocess.run(argv, capture_output=True, text=True)
        if result.returncode:
            raise ValueError(result.stderr.strip() or
                             f"{' '.join(argv[:1])} failed with {result.returncode}")
        return result.stdout

    objects = []
    for index, item in enumerate([*sources, ROOT / "sdk/evo_runtime.c"]):
        obj = scratch / f"program-{index:02d}.o"
        tool("arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-Os",
             "-ffreestanding", "-fno-builtin", "-fno-stack-protector",
             "-fno-unwind-tables", "-fno-asynchronous-unwind-tables",
             "-ffunction-sections", "-fdata-sections", "-I", str(ROOT / "sdk"),
             "-c", str(item), "-o", str(obj))
        objects.append(obj)
    tool("arm-none-eabi-ld", "-T", str(ROOT / "sdk/evop.ld"),
         "--gc-sections", "--no-warn-rwx-segments", "-o", str(elf),
         *(str(obj) for obj in objects))
    symbols = tool("arm-none-eabi-nm", "-n", str(elf))
    if not re.search(rf"^{LOAD_ADDRESS:08x}\s+[Tt]\s+evo_entry$",
                     symbols, re.MULTILINE):
        raise ValueError("evo_entry is not at the EVOP RAM entry address")
    if "There are no relocations in this file." not in tool(
            "arm-none-eabi-readelf", "-r", str(elf)):
        raise ValueError("linked EVOP image still has relocations")
    sections = tool("arm-none-eabi-readelf", "-SW", str(elf))
    for line in sections.splitlines():
        match = re.match(
            r"\s*\[\s*\d+\]\s+(\S+)\s+\S+\s+[0-9a-f]+\s+"
            r"[0-9a-f]+\s+[0-9a-f]+\s+[0-9a-f]+\s+([A-Z]+)\b", line)
        if match and "A" in match.group(2) and match.group(1) != ".image":
            raise ValueError(f"linked EVOP has unloaded section {match.group(1)}")
    tool("arm-none-eabi-objcopy", "-j", ".image", "-O", "binary",
         str(elf), str(binary))
    image = binary.read_bytes()
    def address(name: str) -> int:
        match = re.search(rf"^([0-9a-f]+)\s+\w\s+{name}$", symbols, re.MULTILINE)
        if not match:
            raise ValueError(f"linked EVOP is missing {name}")
        return int(match.group(1), 16)
    bss_start = address("__evop_bss_start") - LOAD_ADDRESS
    bss_end = address("__evop_bss_end") - LOAD_ADDRESS
    if (not 0 <= bss_start <= bss_end <= len(image) or
            any(image[bss_start:bss_end])):
        raise ValueError("linked EVOP BSS is not zero-filled in the load image")
    return image


def pack(code: bytes) -> bytes:
    if not code or len(code) > 32768 or len(code) & 1:
        raise ValueError("EVOP load image must be 2..32768 bytes and halfword aligned")
    header = HEADER.pack(MAGIC, VERSION, 0, HEADER.size, len(code),
                         0, 0, zlib.crc32(code), 0)
    return header + code


def unpack(container: bytes) -> bytes:
    if len(container) < HEADER.size:
        raise ValueError("truncated EVOP header")
    magic, version, minor, header_size, code_size, bss_size, entry, checksum, flags = HEADER.unpack_from(container)
    if (magic != MAGIC or version != VERSION or minor != 0 or
            header_size != HEADER.size or not 0 < code_size <= 32768 or
            code_size & 1 or bss_size != 0 or entry != 0 or flags != 0 or
            len(container) != header_size + code_size):
        raise ValueError("unsupported or malformed EVOP v1 container")
    code = container[header_size:]
    if zlib.crc32(code) != checksum:
        raise ValueError("EVOP code checksum mismatch")
    return code


def transfer_source(container: bytes) -> str:
    unpack(container)
    encoded = container.hex()
    return "#EVOP1\n" + "".join(
        "#" + encoded[index:index + 64] + "\n"
        for index in range(0, len(encoded), 64))


def parse_transfer_source(source: str) -> bytes:
    lines = source.splitlines()
    if not lines or lines[0] != "#EVOP1" or not lines[1:]:
        raise ValueError("missing EVOP transfer marker")
    if any(not line.startswith("#") or len(line) > 65 for line in lines[1:]):
        raise ValueError("malformed EVOP transfer lines")
    try:
        container = bytes.fromhex("".join(line[1:] for line in lines[1:]))
    except ValueError as exc:
        raise ValueError("invalid EVOP transfer hex") from exc
    unpack(container)
    return container


def build(source: Path | list[Path], output: Path, transfer_output: Path | None = None,
          *, linked: bool = False) -> dict:
    if linked:
        code = compile_linked(source, output.parent / ".evop-build")
    else:
        if not isinstance(source, Path):
            raise ValueError("multi-file EVOP projects require --linked")
        code, _ = compile_payload(source, output.parent / ".evop-build")
    container = pack(code)
    if unpack(container) != code:
        raise RuntimeError("EVOP builder failed round trip")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(container)
    if transfer_output is not None:
        script = transfer_source(container)
        if parse_transfer_source(script) != container:
            raise RuntimeError("EVOP transfer encoding failed round trip")
        transfer_output.parent.mkdir(parents=True, exist_ok=True)
        transfer_output.write_text(script, encoding="ascii")
    return {"output": str(output), "format": "EVOP/1", "abi": VERSION,
            "link_mode": "fixed-ram" if linked else "relocation-free-object",
            "code_bytes": len(code), "container_bytes": len(container),
            "transfer_script": str(transfer_output) if transfer_output else None,
            "sha256": hashlib.sha256(container).hexdigest(),
            "scope": "host-built; runner hardware validation pending"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, nargs="?")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--transfer-script", type=Path,
                        help="write a comment-only Python carrier for WebTILP")
    parser.add_argument("--inspect", type=Path)
    parser.add_argument("--linked", action="store_true",
                        help="link code and mutable data at the fixed runner RAM address")
    args = parser.parse_args()
    if args.inspect:
        if args.source or args.output or args.transfer_script or args.linked:
            parser.error("--inspect takes no source or output")
        code = unpack(args.inspect.read_bytes())
        info = {"format": "EVOP/1", "code_bytes": len(code),
                "sha256": hashlib.sha256(args.inspect.read_bytes()).hexdigest()}
    else:
        if not args.source or not args.output:
            parser.error("source and --output are required")
        try:
            info = build(args.source.resolve(), args.output.resolve(),
                         args.transfer_script.resolve() if args.transfer_script else None,
                         linked=args.linked)
        except ValueError as exc:
            parser.error(str(exc))
    import json
    print(json.dumps(info, indent=2))


if __name__ == "__main__":
    main()
