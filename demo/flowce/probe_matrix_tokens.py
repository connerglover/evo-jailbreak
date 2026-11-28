"""Sample OS 7.1.0.4421 Matrix A bytes through independent guest transfers."""

from __future__ import annotations

import json
import argparse
import pathlib
import struct
import subprocess
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cbor2

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT

PROBE = ROOT / "target/release/probe_matrix_a.exe"
OUT = ROOT / ".build/flowce/matrix-token-probe"
CASES = {
    "one-first": "1,0\n0,0\n",
    "one-second": "0,1\n0,0\n",
    "one-third": "0,0\n1,0\n",
    "one-fourth": "0,0\n0,1\n",
    "two-digit": "12,34\n56,78\n",
    "negative": "-1,0\n0,0\n",
    "decimal": "1.5,0\n0,0\n",
    "large": "255,256\n32767,65535\n",
    "negative-large": "-12,-256\n-32767,0\n",
    "half": "0.5,0\n0,0\n",
    "quarter": "1.25,0\n0,0\n",
    "pi-ish": "3.14,0\n0,0\n",
    "negative-decimal": "-1.5,0\n0,0\n",
    "ten-and-half": "10.5,0\n0,0\n",
    "small-decimal": "0.001,0\n0,0\n",
    "large-decimal": "123.456,0\n0,0\n",
    "negative-large-decimal": "-123.456,0\n0,0\n",
    "precise-decimal": "1.234567890123456,0\n0,0\n",
    "tiny-decimal": "0.00000001,0\n0,0\n",
}


def checked(args: list[str], label: str) -> None:
    result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
    (OUT / f"{label}.log").write_text(result.stdout + result.stderr, encoding="utf-8")
    if result.returncode:
        raise RuntimeError(f"{label}: {(result.stdout + result.stderr)[-800:]}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", nargs="*", choices=tuple(CASES),
                        help="probe these cases only (default: all)")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    checked(["cargo", "build", "--release", "--bin", "probe_matrix_a"], "build")
    report = {}
    for label in args.cases or CASES:
        csv_text = CASES[label]
        csv = OUT / f"{label}.csv"
        csv.write_text(csv_text, encoding="ascii")
        flash = OUT / f"{label}.flash"
        flash.unlink(missing_ok=True)
        checked([str(CLI), "provision", str(BUNDLE), "--flash-file", str(flash)],
                f"{label}-provision")
        resource = OUT / f"{label}.cbor"
        checked([str(PROBE), str(BUNDLE), str(flash), str(csv),
                 str(OUT / f"{label}.state"), str(resource)], f"{label}-transfer")
        payload = cbor2.loads(resource.read_bytes())
        data = payload["data"]
        if not (payload["rows"] == payload["cols"] == 2 and len(data) % 2 == 0):
            raise RuntimeError(f"{label}: unexpected matrix shape")
        words = struct.unpack("<" + "H" * (len(data) // 2), data)
        report[label] = {
            "csv": csv_text.strip(), "arraylen": payload["arraylen"],
            "data_hex": data.hex(), "words": list(words),
            "guest_reset_count": 0,
        }
        print(f"{label}: {words}", flush=True)
    (OUT / "report.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
