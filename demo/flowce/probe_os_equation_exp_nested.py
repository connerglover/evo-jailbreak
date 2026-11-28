"""Record the native Evo Y= token shape for e^(sin(X))."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import sys
import tempfile

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cbor2

from demo.flowce.audit_main_memory import ROOT
from demo.flowce.probe_os_equation import checked, guest

EXPECTED = bytes.fromhex("3ce410e43fe417e811e411e411e40000")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("native_probe", type=pathlib.Path,
                        help="work_dir printed by probe_os_equation_functions.py")
    args = parser.parse_args()
    source = args.native_probe.resolve()
    out = pathlib.Path(tempfile.mkdtemp(prefix="os-equation-exp-nested-",
                                        dir=ROOT / ".build/flowce"))
    flash = out / "nested.flash"
    shutil.copyfile(source / "base.flash", flash)
    state = guest(out, "nested", flash, source / "yequ.state",
                  "2nd ln sin xton rparen rparen enter wait=500", 400_000_000)
    resource_path = out / "nested.cbor"
    output = checked([str(ROOT / "target/release/export_os_equation.exe"),
                      str(flash), str(state), str(resource_path),
                      str(out / "export.state")], out / "export.log")
    resource = cbor2.loads(resource_path.read_bytes())
    if (resource.get("metaData", {}).get("type") != 7 or
            resource.get("metaData", {}).get("name") != bytes.fromhex("40e80000") or
            resource.get("data") != EXPECTED or "guest resets=0" not in output):
        raise RuntimeError(f"native nested exponential differs: {resource!r}")
    evidence = ROOT / "demo/flowce/evidence"
    shutil.copyfile(resource_path, evidence / "flowevo-os-equation-exp-nested.cbor")
    report = {
        "firmware_version": "7.1.0.4421",
        "emulator_only": True,
        "physical_hardware_tested": False,
        "guest_editor_input": "e^(sin(X))",
        "native_data_hex": EXPECTED.hex(),
        "resource_sha256": hashlib.sha256(resource_path.read_bytes()).hexdigest(),
        "screen_sha256": hashlib.sha256((out / "nested.png").read_bytes()).hexdigest(),
        "guest_reset_count": 0,
    }
    (evidence / "flowevo-os-equation-exp-nested.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"work_dir: {out}")


if __name__ == "__main__":
    main()
