"""Convert a verified TI-84 Evo OS Matrix A CBOR resource to a FlowEVO carrier.

Only the observed signed-integer token subset is decoded. Other numeric forms
are rejected until their native encoding is independently established.
"""

from __future__ import annotations

import argparse
import hashlib
import pathlib
import struct

import cbor2

from pack_flowevo_matrix import DEFAULT_MPY, build_carrier

ROW, END = 0x00E5, 0x00D9
POSITIVE, NEGATIVE = 0x001F, 0x0020


def read_matrix(source: pathlib.Path) -> list[list[float]]:
    resource = cbor2.loads(source.read_bytes())
    if not isinstance(resource, dict):
        raise ValueError("expected one Evo matrix resource")
    meta = resource.get("metaData")
    if not (isinstance(meta, dict) and meta.get("type") == 6 and
            meta.get("version") == 1 and meta.get("flags") == 1 and
            meta.get("name") == b"\x20\xe8\x00\x00" and
            resource.get("version") == 2):
        raise ValueError("expected archived OS 7.1.0.4421 Matrix A metadata")
    rows, columns = resource.get("rows"), resource.get("cols")
    data, arraylen = resource.get("data"), resource.get("arraylen")
    if not (type(rows) is int and type(columns) is int and
            1 <= rows <= 99 and 1 <= columns <= 99 and
            isinstance(data, bytes) and type(arraylen) is int and
            resource.get("size") == len(data) and len(data) % 2 == 0 and
            arraylen == len(data) // 2 - 2):
        raise ValueError("invalid Evo matrix shape or token length")
    words = struct.unpack("<" + "H" * (len(data) // 2), data)
    if words[-2:] != (0, 0):
        raise ValueError("Evo matrix token trailer differs")
    tokens = words[:arraylen]
    position = 0

    def expect(value: int) -> None:
        nonlocal position
        if position >= len(tokens) or tokens[position] != value:
            raise ValueError(f"unsupported Evo matrix token at word {position}")
        position += 1

    expect(ROW)
    reversed_rows: list[list[float]] = []
    for _ in range(rows):
        expect(ROW)
        reversed_cells: list[float] = []
        for _ in range(columns):
            if position + 2 <= len(tokens) and tokens[position:position + 2] == (0, POSITIVE):
                reversed_cells.append(0.0)
                position += 2
            elif (position + 3 <= len(tokens) and tokens[position + 1] == 1 and
                  tokens[position + 2] in (POSITIVE, NEGATIVE) and tokens[position] != 0):
                magnitude = tokens[position]
                reversed_cells.append(float(-magnitude if tokens[position + 2] == NEGATIVE
                                            else magnitude))
                position += 3
            else:
                raise ValueError(f"unsupported Evo numeric token at word {position}")
        expect(END)
        reversed_rows.append(list(reversed(reversed_cells)))
    expect(END)
    if position != len(tokens):
        raise ValueError("trailing Evo matrix tokens")
    return list(reversed(reversed_rows))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=pathlib.Path,
                        help="Matrix A CBOR resource exported from OS 7.1.0.4421")
    parser.add_argument("--file-id", type=int, default=901)
    parser.add_argument("--mpy-cross", type=pathlib.Path, default=DEFAULT_MPY)
    parser.add_argument("--output", type=pathlib.Path)
    args = parser.parse_args()
    rows = read_matrix(args.source)
    output = args.output or pathlib.Path(f"FEF{args.file_id}0.8mp2")
    packed = build_carrier("A", rows, args.mpy_cross, args.file_id)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(packed)
    print(f"{output}: Evo Matrix A {len(rows)}x{len(rows[0])} -> FlowEVO MATA, "
          f"sha256 {hashlib.sha256(packed).hexdigest()}")


if __name__ == "__main__":
    main()
