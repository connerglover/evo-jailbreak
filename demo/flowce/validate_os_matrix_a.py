"""Verify the OS 7.1.0.4421 Matrix A transfer and native Archive payload."""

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

import cbor2

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT

PROBE = ROOT / "target/release/probe_matrix_a.exe"
CASES = {
    "one-four": {
        "csv": b"1,2\n3,4\n", "arraylen": 18,
        "data": "e500e500040001001f00030001001f00d900e500020001001f00010001001f00d900d90000000000",
    },
    "zeros": {
        "csv": b"0,0\n0,0\n", "arraylen": 14,
        "data": "e500e50000001f0000001f00d900e50000001f0000001f00d900d90000000000",
    },
}


def command(out: pathlib.Path, name: str, args: list[str]) -> str:
    result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
    output = result.stdout + result.stderr
    (out / f"{name}.log").write_text(output, encoding="utf-8")
    if result.returncode:
        raise RuntimeError(f"{name} failed: {output[-1000:]}")
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=pathlib.Path,
                        default=ROOT / ".build/flowce/matrix-a-validation")
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    command(out, "build", ["cargo", "build", "--release", "--bin", "probe_matrix_a"])
    result = {}
    for label, spec in CASES.items():
        csv = out / f"{label}.csv"
        csv.write_bytes(spec["csv"])
        flash = out / f"{label}.flash"
        flash.unlink(missing_ok=True)
        command(out, f"{label}-provision", [str(CLI), "provision", str(BUNDLE),
                                             "--flash-file", str(flash)])
        output = command(out, f"{label}-transfer", [str(PROBE), str(BUNDLE),
                                                     str(flash), str(csv),
                                                     str(out / f"{label}.state"),
                                                     str(out / f"{label}.cbor")])
        if "guest Matrix A:" not in output or "archived=true" not in output:
            raise RuntimeError(f"{label}: guest did not report archived Matrix A")
        raw = (out / f"{label}.cbor").read_bytes()
        payload = cbor2.loads(raw)
        metadata = payload.get("metaData", {})
        if (metadata.get("type") != 6 or metadata.get("version") != 1 or
                metadata.get("flags") != 1 or
                metadata.get("name") != b"\x20\xe8\x00\x00" or
                payload.get("version") != 2 or payload.get("rows") != 2 or
                payload.get("cols") != 2 or
                payload.get("arraylen") != spec["arraylen"] or
                payload.get("data", b"").hex() != spec["data"] or
                payload.get("size") != len(payload["data"])):
            raise RuntimeError(f"{label}: Matrix A resource differs: {payload}")
        flash_bytes = flash.read_bytes()
        position = flash_bytes.find(payload["data"])
        if (position < 16 or flash_bytes.count(payload["data"]) != 1 or
                flash_bytes.find(raw) != -1):
            raise RuntimeError(f"{label}: native payload is not uniquely archived")
        result[label] = {
            "csv_hex": spec["csv"].hex(),
            "resource_sha256": hashlib.sha256(raw).hexdigest(),
            "resource_bytes": len(raw),
            "rows": payload["rows"], "columns": payload["cols"],
            "arraylen": payload["arraylen"],
            "native_payload_bytes": len(payload["data"]),
            "native_payload_hex": payload["data"].hex(),
            "native_payload_file_offset": f"0x{position:08x}",
            "guest_reset_count": 0,
        }
    report = {"firmware_version": "7.1.0.4421", "emulator_only": True,
              "physical_hardware_tested": False,
              "bundle_sha256": hashlib.sha256(BUNDLE.read_bytes()).hexdigest(),
              "matrix_name_token_hex": "20e80000", "cases": result}
    (out / "matrix-a-verify.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
