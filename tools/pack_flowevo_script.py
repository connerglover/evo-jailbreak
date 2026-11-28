"""Pack a text FlowCE script as a FlowEVO OS 7.1 Archive file carrier.

This is a diagnostic transport for the experimental FEFnnns named-file
adapter. The script is interpreted by FlowCE/Giac after selecting Run script;
the carrier's MPY code is never imported or used as the script runtime.
"""

from __future__ import annotations

import argparse
import pathlib
import re
import struct
import subprocess
import tempfile
import zlib

from pack_module import package

DEFAULT_MPY = (pathlib.Path(__file__).resolve().parents[1] /
               ".build/mpy-v5-env/Lib/site-packages/mpy_cross/mpy-cross.exe")


def package_script(filename: str, script: bytes, mpy: bytes,
                   file_id: int = 900, slot: int = 0) -> bytes:
    encoded = filename.encode("ascii")
    if (not re.fullmatch(rb"[\x20-\x7e]{1,32}\.py", encoded) or
            len(encoded) > 32 or any(char in encoded for char in b"/\\:")):
        raise ValueError("filename must be printable ASCII, end in .py, and fit 32 bytes")
    if not 900 <= file_id <= 999 or slot not in (0, 1):
        raise ValueError("downloaded file ID must be 900..999 and slot must be 0 or 1")
    if not script or len(script) > 24576 or b"\0" in script:
        raise ValueError("script must be 1..24576 bytes without NUL")
    if not mpy.startswith(b"M\x05\x03\x1f"):
        raise ValueError("MPY compiler must produce v5 cache-lookup bytecode")
    module = f"FEF{file_id:03d}{slot}"
    crc = zlib.crc32(encoded + script)
    record = (struct.pack("<8I", 0x4e564546, 1, 1, len(script), crc,
                          file_id, slot, len(encoded)) +
              encoded + b"\0" + script + b"\0")
    # The OS converts the received type 18 package to an internal type 19
    # module. Two inert separator bytes place FEVN at the same 52-byte offset
    # as the guest writer; package() supplies the record's terminal NUL.
    return package(module, mpy + b"\0\0" + record[:-1])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=pathlib.Path)
    parser.add_argument("--filename", help="guest script name; defaults to source basename")
    parser.add_argument("--file-id", type=int, default=900)
    parser.add_argument("--mpy-cross", type=pathlib.Path, default=DEFAULT_MPY)
    parser.add_argument("--output", type=pathlib.Path)
    args = parser.parse_args()
    filename = args.filename or args.source.name
    output = args.output or pathlib.Path(f"FEF{args.file_id:03d}0.8mp2")
    with tempfile.TemporaryDirectory() as directory:
        carrier = pathlib.Path(directory) / "FESESS0.py"
        carrier.write_text("# FlowEVO Archive file carrier; do not import.\n", encoding="ascii")
        compiled = pathlib.Path(directory) / "FESESS0.mpy"
        subprocess.run([str(args.mpy_cross), "-mcache-lookup-bc",
                        "-msmall-int-bits=31", "-s", "FESESS0.py", "-o",
                        str(compiled), str(carrier)], check=True)
        package = package_script(filename, args.source.read_bytes(),
                                 compiled.read_bytes(), args.file_id)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(package)
    print(f"{output}: {len(package)} bytes, script {filename}")


if __name__ == "__main__":
    main()
