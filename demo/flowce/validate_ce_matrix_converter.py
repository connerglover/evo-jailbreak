"""Check a CE .8xm to FlowEVO carrier conversion against the CSV path."""

from __future__ import annotations

import hashlib
import json
import pathlib
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from tivars.types.matrix import TIMatrix

from convert_ce_matrix import read_matrix
from pack_flowevo_matrix import DEFAULT_MPY, build_carrier

OUT = ROOT / ".build/flowce/ce-matrix-conversion"
EXPECTED_CE_SHA256 = "6e922db912fe368a298ae6269d96bca4723bff62d6f08b87968e3674e3dac56b"
EXPECTED_CARRIER_SHA256 = "b2fb691026fc835994af524817bb3ef07ea3d7d0f827a43cf14e974311703df0"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def reject(path: pathlib.Path, fragment: str) -> None:
    try:
        read_matrix(path)
    except ValueError as exc:
        if fragment not in str(exc):
            raise RuntimeError(f"unexpected rejection for {path}: {exc}") from exc
    else:
        raise RuntimeError(f"invalid CE matrix was accepted: {path}")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    source = OUT / "sample.8xm"
    ce_bytes = bytes(TIMatrix([[1, 2.5], [-3, 4]], name="[A]").export())
    source.write_bytes(ce_bytes)
    if digest(ce_bytes) != EXPECTED_CE_SHA256:
        raise RuntimeError("pinned synthetic CE matrix bytes changed")
    letter, rows = read_matrix(source)
    if (letter, rows) != ("A", [[1.0, 2.5], [-3.0, 4.0]]):
        raise RuntimeError("CE matrix decode differs")
    converted = build_carrier(letter, rows, DEFAULT_MPY)
    from_csv = build_carrier("A", [[1.0, 2.5], [-3.0, 4.0]], DEFAULT_MPY)
    if converted != from_csv or digest(converted) != EXPECTED_CARRIER_SHA256:
        raise RuntimeError("CE carrier differs from guest-validated CSV carrier")
    (OUT / "converted.8mp2").write_bytes(converted)

    damaged = bytearray(ce_bytes)
    damaged[-1] ^= 1
    corrupt = OUT / "bad-checksum.8xm"
    corrupt.write_bytes(damaged)
    reject(corrupt, "checksum")
    exact = OUT / "exact-fraction.8xm"
    exact.write_bytes(bytes(TIMatrix([["1/2"]], name="[B]").export()))
    reject(exact, "exact or unsupported")
    report = {
        "source": "synthetic TI-84 Plus CE matrix from tivars 1.1.1",
        "independent_ce_export_tested": False,
        "physical_hardware_tested": False,
        "ce_file_sha256": digest(ce_bytes),
        "converted_carrier_sha256": digest(converted),
        "matrix_name": letter,
        "matrix_values": rows,
        "carrier_matches_guest_validated_csv_path": True,
        "corrupt_checksum_rejected": True,
        "exact_fraction_rejected_before_lossy_conversion": True,
    }
    (OUT / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
