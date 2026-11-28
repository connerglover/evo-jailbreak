"""Check OS 7.1.0.4421 matrix names A..J through fresh guest USB boots."""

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
OUT = ROOT / ".build/flowce/matrix-name-probe"
EXPECTED_DATA = bytes.fromhex(
    "e500e500040001001f00030001001f00d900e500020001001f00010001001f00d900d90000000000")


def checked(args: list[str], label: str) -> str:
    result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
    output = result.stdout + result.stderr
    (OUT / f"{label}.log").write_text(output, encoding="utf-8")
    if result.returncode:
        raise RuntimeError(f"{label}: {output[-800:]}")
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("names", nargs="*", help="matrix letters (default: A..J)")
    args = parser.parse_args()
    names = args.names or list("ABCDEFGHIJ")
    if any(len(name) != 1 or name not in "ABCDEFGHIJ" for name in names):
        parser.error("names must be single letters A..J")
    OUT.mkdir(parents=True, exist_ok=True)
    checked(["cargo", "build", "--release", "--bin", "probe_matrix_a"], "build")
    report = {}
    for name in names:
        csv = OUT / f"matrix-{name}.csv"
        csv.write_text("1,2\n3,4\n", encoding="ascii")
        flash = OUT / f"matrix-{name}.flash"
        flash.unlink(missing_ok=True)
        checked([str(CLI), "provision", str(BUNDLE), "--flash-file", str(flash)],
                f"{name}-provision")
        resource = OUT / f"matrix-{name}.cbor"
        checked([str(PROBE), str(BUNDLE), str(flash), str(csv),
                 str(OUT / f"matrix-{name}.state"), str(resource), name],
                f"{name}-transfer")
        raw = resource.read_bytes()
        payload = cbor2.loads(raw)
        token = bytes((0x20 + ord(name) - ord("A"), 0xe8, 0, 0))
        if (payload.get("metaData", {}).get("name") != token or
                payload.get("metaData", {}).get("type") != 6 or
                payload.get("rows") != 2 or payload.get("cols") != 2 or
                payload.get("data") != EXPECTED_DATA):
            raise RuntimeError(f"{name}: OS matrix resource differed")
        report[name] = {"name_token_hex": token.hex(),
                        "resource_sha256": hashlib.sha256(raw).hexdigest(),
                        "native_data_sha256": hashlib.sha256(EXPECTED_DATA).hexdigest(),
                        "guest_reset_count": 0}
        print(f"{name}: {token.hex()}", flush=True)
    (OUT / "report.json").write_text(json.dumps({"firmware_version": "7.1.0.4421",
                                                   "emulator_only": True,
                                                   "names": report}, indent=2) + "\n")


if __name__ == "__main__":
    main()
