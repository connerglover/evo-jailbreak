"""Sample non-2x2 Evo OS matrices through fresh guest USB transfers."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import subprocess
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools"))

import cbor2

from convert_evo_matrix import read_matrix
from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT

PROBE = ROOT / "target/release/probe_matrix_a.exe"
EVIDENCE = ROOT / "demo/flowce/evidence"
CASES = {
    "one-one": ("11\n", [[11.0]]),
    "two-three": ("1,2,3\n4,5,6\n", [[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]]),
    "three-one": ("7\n8\n9\n", [[7.0], [8.0], [9.0]]),
    "four-four": ("1,2,3,4\n5,6,7,8\n9,10,11,12\n13,14,15,16\n",
                  [[float(4 * row + col + 1) for col in range(4)]
                   for row in range(4)]),
    "ten-ten": ("".join(",".join(str(10 * row + col + 1) for col in range(10)) + "\n"
                        for row in range(10)),
                [[float(10 * row + col + 1) for col in range(10)]
                 for row in range(10)]),
}


def checked(args: list[str], out: pathlib.Path, label: str) -> None:
    result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
    (out / f"{label}.log").write_text(result.stdout + result.stderr, encoding="utf-8")
    if result.returncode:
        raise RuntimeError(f"{label}: {(result.stdout + result.stderr)[-1000:]}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=pathlib.Path,
                        default=ROOT / ".build/flowce/native-matrix-shapes")
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    checked(["cargo", "build", "--release", "--bin", "probe_matrix_a"], out, "build")
    report = {"os_version": "7.1.0.4421", "emulator_only": True,
              "physical_hardware_tested": False, "cases": {}}
    for label, (csv, expected) in CASES.items():
        source = out / f"{label}.csv"
        source.write_text(csv, encoding="ascii")
        flash = out / f"{label}.flash"
        flash.unlink(missing_ok=True)
        checked([str(CLI), "provision", str(BUNDLE), "--flash-file", str(flash)],
                out, f"{label}-provision")
        resource = out / f"{label}.cbor"
        checked([str(PROBE), str(BUNDLE), str(flash), str(source),
                 str(out / f"{label}.state"), str(resource)],
                out, f"{label}-transfer")
        name, values = read_matrix(resource)
        payload = cbor2.loads(resource.read_bytes())
        data = payload["data"]
        flash_bytes = flash.read_bytes()
        if (name != "A" or values != expected or flash_bytes.count(data) != 1):
            raise RuntimeError(f"{label}: guest matrix or Archive payload differs")
        if len(data) - 2 * payload["arraylen"] != payload["rows"] * payload["cols"]:
            raise RuntimeError(f"{label}: zero tail does not equal cell count")
        retained = EVIDENCE / f"flowevo-os-matrix-a-shape-{label}.cbor"
        retained.write_bytes(resource.read_bytes())
        report["cases"][label] = {
            "csv": csv, "rows": payload["rows"], "columns": payload["cols"],
            "arraylen": payload["arraylen"], "data_bytes": len(data),
            "zero_tail_bytes": len(data) - 2 * payload["arraylen"],
            "archive_file_offset": f"0x{flash_bytes.find(data):08x}",
            "resource_sha256": hashlib.sha256(resource.read_bytes()).hexdigest(),
            "values": values, "guest_reset_count": 0,
        }
        print(f"{label}: {payload['rows']}x{payload['cols']}, "
              f"{report['cases'][label]['zero_tail_bytes']} zero tail bytes", flush=True)
    (EVIDENCE / "flowevo-os-matrix-shapes.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
