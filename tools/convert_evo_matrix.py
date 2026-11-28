"""Convert a verified TI-84 Evo OS matrix A..J CBOR resource to FlowEVO.

Only observed signed integers and the tested packed-decimal token form are
decoded. Other numeric forms are rejected.
"""

from __future__ import annotations

import argparse
import hashlib
import math
import pathlib
import struct
from decimal import Decimal

import cbor2

from pack_flowevo_matrix import DEFAULT_MPY, build_carrier

ROW, END = 0x00E5, 0x00D9
POSITIVE, NEGATIVE = 0x001F, 0x0020
DECIMAL = 0x0023


def read_matrix(source: pathlib.Path) -> tuple[str, list[list[float]]]:
    resource = cbor2.loads(source.read_bytes())
    if not isinstance(resource, dict):
        raise ValueError("expected one Evo matrix resource")
    meta = resource.get("metaData")
    token_name = meta.get("name") if isinstance(meta, dict) else None
    if not (isinstance(meta, dict) and meta.get("type") == 6 and
            meta.get("version") == 1 and meta.get("flags") == 1 and
            isinstance(token_name, bytes) and len(token_name) == 4 and
            0x20 <= token_name[0] <= 0x29 and token_name[1:] == b"\xe8\x00\x00" and
            resource.get("version") == 2):
        raise ValueError("expected archived OS 7.1.0.4421 matrix A..J metadata")
    name = chr(ord("A") + token_name[0] - 0x20)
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
            elif position + 6 <= len(tokens) and tokens[position + 5] == DECIMAL:
                # Four LE words hold 16 BCD digits, most significant digit
                # first. The next word is signed base-10 exponent in its high
                # byte and sign (01/ff) in its low byte.
                digits = "".join(f"{word:04x}" for word in
                                 reversed(tokens[position:position + 4]))
                exp_sign = tokens[position + 4]
                sign = exp_sign & 0xff
                exponent = (exp_sign >> 8) & 0xff
                if exponent >= 128:
                    exponent -= 256
                if (not digits or digits[0] == "0" or any(char > "9" for char in digits)
                        or sign not in (1, 0xff)):
                    raise ValueError(f"unsupported Evo decimal token at word {position}")
                number = float(Decimal(digits).scaleb(exponent - 15))
                if not math.isfinite(number) or number == 0:
                    raise ValueError("Evo decimal is outside finite FlowEVO range")
                reversed_cells.append(-number if sign == 0xff else number)
                position += 6
            else:
                raise ValueError(f"unsupported Evo numeric token at word {position}")
        expect(END)
        reversed_rows.append(list(reversed(reversed_cells)))
    expect(END)
    if position != len(tokens):
        raise ValueError("trailing Evo matrix tokens")
    return name, list(reversed(reversed_rows))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=pathlib.Path,
                        help="matrix A..J CBOR resource exported from OS 7.1.0.4421")
    parser.add_argument("--file-id", type=int, default=901)
    parser.add_argument("--mpy-cross", type=pathlib.Path, default=DEFAULT_MPY)
    parser.add_argument("--output", type=pathlib.Path)
    args = parser.parse_args()
    name, rows = read_matrix(args.source)
    output = args.output or pathlib.Path(f"FEF{args.file_id}0.8mp2")
    packed = build_carrier(name, rows, args.mpy_cross, args.file_id)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(packed)
    print(f"{output}: Evo Matrix {name} {len(rows)}x{len(rows[0])} -> FlowEVO MAT{name}, "
          f"sha256 {hashlib.sha256(packed).hexdigest()}")


if __name__ == "__main__":
    main()
