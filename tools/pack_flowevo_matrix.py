"""Pack a CSV matrix as a FlowEVO MATA..MATJ Archive carrier.

The record is an Evo-side interchange format, not a TI CE .8xv decoder.
"""

from __future__ import annotations

import argparse
import csv
import math
import pathlib
import struct
import subprocess
import tempfile
import zlib

from pack_module import package

DEFAULT_MPY = (pathlib.Path(__file__).resolve().parents[1] /
               ".build/mpy-v5-env/Lib/site-packages/mpy_cross/mpy-cross.exe")


def matrix_bytes(rows: list[list[float]]) -> bytes:
    if not rows or len(rows) > 99 or not rows[0] or len(rows[0]) > 99:
        raise ValueError("matrix dimensions must be 1..99 by 1..99")
    columns = len(rows[0])
    if any(len(row) != columns or not all(math.isfinite(value) for value in row)
           for row in rows):
        raise ValueError("rows must have equal lengths and finite numbers")
    values = [value for row in rows for value in row]
    return struct.pack("<4sBBBB", b"EVM1", len(rows), columns, 0, 0) + \
        struct.pack(f"<{len(values)}d", *values)


def package_matrix(letter: str, payload: bytes, mpy: bytes,
                   file_id: int = 901, slot: int = 0) -> bytes:
    if len(letter) != 1 or letter not in "ABCDEFGHIJ":
        raise ValueError("matrix name must be A..J")
    if not 900 <= file_id <= 999 or slot not in (0, 1):
        raise ValueError("downloaded file ID must be 900..999 and slot 0 or 1")
    if not mpy.startswith(b"M\x05\x03\x1f"):
        raise ValueError("MPY compiler must produce v5 cache-lookup bytecode")
    if (not (16 <= len(payload) <= 78416) or payload[:4] != b"EVM1" or
            not 1 <= payload[4] <= 99 or not 1 <= payload[5] <= 99 or
            payload[6:8] != b"\0\0" or
            len(payload) != 8 + 8 * payload[4] * payload[5]):
        raise ValueError("matrix record header or length is invalid")
    name = f"MAT{letter}".encode("ascii")
    module = f"FEF{file_id:03d}{slot}"
    crc = zlib.crc32(name + payload)
    record = (struct.pack("<8I", 0x4e564546, 1, 1, len(payload), crc,
                          file_id, slot, len(name)) +
              name + b"\0" + payload + b"\0")
    return package(module, mpy + b"\0\0" + record[:-1])


def build_carrier(letter: str, rows: list[list[float]], mpy_cross: pathlib.Path,
                  file_id: int = 901) -> bytes:
    payload = matrix_bytes(rows)
    with tempfile.TemporaryDirectory() as directory:
        carrier = pathlib.Path(directory) / "FESESS0.py"
        carrier.write_text("# FlowEVO matrix carrier; do not import.\n", encoding="ascii")
        compiled = pathlib.Path(directory) / "FESESS0.mpy"
        subprocess.run([str(mpy_cross), "-mcache-lookup-bc",
                        "-msmall-int-bits=31", "-s", "FESESS0.py", "-o",
                        str(compiled), str(carrier)], check=True)
        return package_matrix(letter, payload, compiled.read_bytes(), file_id)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=pathlib.Path, help="rectangular CSV of finite numbers")
    parser.add_argument("--name", required=True, help="FlowCE matrix name A..J")
    parser.add_argument("--file-id", type=int, default=901)
    parser.add_argument("--mpy-cross", type=pathlib.Path, default=DEFAULT_MPY)
    parser.add_argument("--output", type=pathlib.Path)
    args = parser.parse_args()
    with args.source.open(newline="", encoding="utf-8-sig") as handle:
        rows = [[float(cell.strip()) for cell in row]
                for row in csv.reader(handle)]
    output = args.output or pathlib.Path(f"FEF{args.file_id:03d}0.8mp2")
    packed = build_carrier(args.name.upper(), rows, args.mpy_cross, args.file_id)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(packed)
    print(f"{output}: {len(rows)}x{len(rows[0])} matrix {args.name.upper()}, "
          f"{len(packed)} carrier bytes")


if __name__ == "__main__":
    main()
