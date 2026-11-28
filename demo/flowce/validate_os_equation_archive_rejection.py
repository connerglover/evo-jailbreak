"""Check the Evo OS Archive action for a native-editor Y1 equation."""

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
from demo.flowce.probe_os_equation import guest


EXPECTED_DATA = bytes.fromhex("3fe417e811e40000")  # native sin(X), NUL
ERROR_PNG_SHA256 = "9a1163ab1f7988565431dab5e3eafaca179d941476d9591fff2b68950821bfb1"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("native_probe", type=pathlib.Path,
                        help="work_dir printed by probe_os_equation_functions.py")
    args = parser.parse_args()
    source = args.native_probe.resolve()
    resource_raw = (source / "sin.cbor").read_bytes()
    resource = cbor2.loads(resource_raw)
    if (resource.get("metaData", {}).get("type") != 7 or
            resource.get("metaData", {}).get("flags") != 6 or
            resource.get("data") != EXPECTED_DATA):
        raise RuntimeError("source probe did not create native OS Y1=sin(X)")

    out = pathlib.Path(tempfile.mkdtemp(prefix="os-equation-archive-attempt-",
                                        dir=ROOT / ".build/flowce"))
    flash = out / "sin.flash"
    shutil.copyfile(source / "sin.flash", flash)
    yvars = guest(out, "yvars", flash, source / "sin.state",
                  "2nd mode wait=300 2nd toggle 2 5 wait=500", 700_000_000)
    guest(out, "archive-error", flash, yvars, "enter wait=500", 400_000_000)
    error_hash = hashlib.sha256((out / "archive-error.png").read_bytes()).hexdigest()
    if error_hash != ERROR_PNG_SHA256:
        raise RuntimeError("Y-Vars Archive action did not show checked ERROR: VARIABLE screen")
    report = {
        "firmware_version": "7.1.0.4421",
        "emulator_only": True,
        "physical_hardware_tested": False,
        "source": "native Evo Y= editor, Y1=sin(X)",
        "source_resource_sha256": hashlib.sha256(resource_raw).hexdigest(),
        "guest_route": "2nd+TOGGLE > Mem Management/Delete > Y-Vars > Y1 > Enter",
        "os_error": "Variable cannot be moved either to or from Archive.",
        "yvars_screenshot_sha256": hashlib.sha256((out / "yvars.png").read_bytes()).hexdigest(),
        "error_screenshot_sha256": error_hash,
        "guest_reset_count": 0,
    }
    evidence = ROOT / "demo/flowce/evidence/flowevo-os-equation-archive-rejection.json"
    evidence.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"work_dir: {out}")


if __name__ == "__main__":
    main()
