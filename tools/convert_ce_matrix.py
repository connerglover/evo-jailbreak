"""Convert one TI-84 Plus CE .8xm matrix to a private FlowEVO Archive carrier."""

from __future__ import annotations

import argparse
import hashlib
import math
import pathlib

from pack_flowevo_matrix import DEFAULT_MPY, build_carrier


def read_matrix(source: pathlib.Path) -> tuple[str, list[list[float]]]:
    try:
        from tivars.types.matrix import TIMatrix
        from tivars.types.real import TIReal
        from tivars.var import TIVarFile
    except ImportError as exc:
        raise RuntimeError("install the pinned CE parser: python -m pip install tivars==1.1.1") from exc

    data = source.read_bytes()
    if source.suffix.lower() != ".8xm" or len(data) < 57 or data[:10] != b"**TI83F*\x1a\x0a":
        raise ValueError("expected a TI-83/84 family .8xm matrix file")
    section_length = int.from_bytes(data[53:55], "little")
    if (len(data) != 55 + section_length + 2 or
            sum(data[55:-2]) & 0xffff != int.from_bytes(data[-2:], "little")):
        raise ValueError("TI variable length or checksum is invalid")
    variable = TIVarFile()
    variable.load_bytes(data)
    if len(variable.entries) != 1 or type(variable.entries[0]) is not TIMatrix:
        raise ValueError("expected exactly one real matrix entry")
    entry = variable.entries[0]
    if len(entry.name) != 3 or entry.name[0] != "[" or entry.name[2] != "]" or \
            entry.name[1] not in "ABCDEFGHIJ":
        raise ValueError("matrix name must be [A] through [J]")
    cells = entry.matrix()
    if not 1 <= len(cells) <= 99 or not 1 <= len(cells[0]) <= 99:
        raise ValueError("matrix dimensions are outside FlowEVO's 1..99 range")
    rows: list[list[float]] = []
    for row in cells:
        converted = []
        for value in row:
            if type(value) is not TIReal:
                raise ValueError(f"exact or unsupported matrix value: {type(value).__name__}")
            number = float(value)
            if not math.isfinite(number):
                raise ValueError("matrix contains a non-finite value")
            converted.append(number)
        rows.append(converted)
    return entry.name[1], rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=pathlib.Path)
    parser.add_argument("--file-id", type=int, default=901)
    parser.add_argument("--mpy-cross", type=pathlib.Path, default=DEFAULT_MPY)
    parser.add_argument("--output", type=pathlib.Path)
    args = parser.parse_args()
    letter, rows = read_matrix(args.source)
    output = args.output or pathlib.Path(f"FEF{args.file_id:03d}0.8mp2")
    packed = build_carrier(letter, rows, args.mpy_cross, args.file_id)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(packed)
    print(f"{output}: CE [{letter}] {len(rows)}x{len(rows[0])} -> "
          f"FlowEVO MATA..MATJ, {len(packed)} bytes, "
          f"sha256 {hashlib.sha256(packed).hexdigest()}")


if __name__ == "__main__":
    main()
