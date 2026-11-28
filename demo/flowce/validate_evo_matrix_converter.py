"""Check the bounded Evo Matrix A integer decoder against guest USB captures."""

from __future__ import annotations

import hashlib
import json
import pathlib
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import cbor2

from convert_evo_matrix import read_matrix
from pack_flowevo_matrix import DEFAULT_MPY, build_carrier

EVIDENCE = ROOT / "demo/flowce/evidence"
OUT = ROOT / ".build/flowce/evo-matrix-conversion"
CASES = {
    "one-four": [[1., 2.], [3., 4.]],
    "zeros": [[0., 0.], [0., 0.]],
    "negative": [[-1., 0.], [0., 0.]],
    "two-digit": [[12., 34.], [56., 78.]],
    "large": [[255., 256.], [32767., 65535.]],
    "negative-large": [[-12., -256.], [-32767., 0.]],
    "decimal": [[1.5, 0.], [0., 0.]],
    "half": [[0.5, 0.], [0., 0.]],
    "quarter": [[1.25, 0.], [0., 0.]],
    "pi-ish": [[3.14, 0.], [0., 0.]],
    "negative-decimal": [[-1.5, 0.], [0., 0.]],
    "ten-and-half": [[10.5, 0.], [0., 0.]],
    "small-decimal": [[0.001, 0.], [0., 0.]],
    "large-decimal": [[123.456, 0.], [0., 0.]],
    "negative-large-decimal": [[-123.456, 0.], [0., 0.]],
    "precise-decimal": [[1.2345678901234, 0.], [0., 0.]],
    "tiny-decimal": [[1e-8, 0.], [0., 0.]],
}
EXPECTED_CARRIER_SHA256 = "d68f7c6ac800f502fbb3fec376659792a0fdb340db2de09f7fcf5c2a86b0dad3"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def reject(path: pathlib.Path) -> None:
    try:
        read_matrix(path)
    except ValueError:
        return
    raise RuntimeError(f"unsupported Evo matrix accepted: {path}")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    sources = {}
    for label, expected in CASES.items():
        source = EVIDENCE / f"flowevo-os-matrix-a-{label}.cbor"
        name, rows = read_matrix(source)
        if (name, rows) != ("A", expected):
            raise RuntimeError(f"{label}: decoded {name} {rows}, expected {expected}")
        sources[label] = digest(source.read_bytes())
    name_sources = {}
    name_carriers = {}
    for letter in "ABCDEFGHIJ":
        source = EVIDENCE / f"flowevo-os-matrix-{letter}.cbor"
        decoded_name, rows = read_matrix(source)
        if (decoded_name, rows) != (letter, [[1., 2.], [3., 4.]]):
            raise RuntimeError(f"Matrix {letter} name or values differed")
        name_sources[letter] = digest(source.read_bytes())
        name_carriers[letter] = digest(build_carrier(letter, rows, DEFAULT_MPY))
    converted = build_carrier("A", read_matrix(EVIDENCE / "flowevo-os-matrix-a-one-four.cbor")[1],
                              DEFAULT_MPY)
    if digest(converted) != EXPECTED_CARRIER_SHA256:
        raise RuntimeError("Evo integer matrix carrier differs from guest-validated image")
    (OUT / "converted.8mp2").write_bytes(converted)

    valid = cbor2.loads((EVIDENCE / "flowevo-os-matrix-a-one-four.cbor").read_bytes())
    for label, mutation in (
        ("wrong-name", lambda value: value["metaData"].update(name=b"B\0\0\0")),
        ("wrong-length", lambda value: value.update(arraylen=value["arraylen"] - 1)),
        ("unknown-token", lambda value: value.update(
            data=value["data"][:6] + b"\xff\xfe" + value["data"][8:])),
    ):
        copy = cbor2.loads(cbor2.dumps(valid))
        mutation(copy)
        path = OUT / f"{label}.cbor"
        path.write_bytes(cbor2.dumps(copy))
        reject(path)
    decimal = cbor2.loads((EVIDENCE / "flowevo-os-matrix-a-decimal.cbor").read_bytes())
    for label, offset, replacement in (("invalid-bcd", 27, 0xa5),
                                       ("invalid-sign", 28, 2)):
        copy = cbor2.loads(cbor2.dumps(decimal))
        damaged = bytearray(copy["data"])
        damaged[offset] = replacement
        copy["data"] = bytes(damaged)
        path = OUT / f"{label}.cbor"
        path.write_bytes(cbor2.dumps(copy))
        reject(path)
    report = {
        "firmware_version": "7.1.0.4421", "emulator_only": True,
        "physical_hardware_tested": False,
        "guest_source_sha256": sources,
        "matrix_name_source_sha256": name_sources,
        "matrix_name_carrier_sha256": name_carriers,
        "decoded_numeric_cases": CASES,
        "damaged_metadata_length_token_bcd_and_sign_rejected": True,
        "converted_carrier_sha256": digest(converted),
    }
    (OUT / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
