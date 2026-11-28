"""Compare FlowEVO and native OS Y1 after a fresh emulator boot."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cbor2

from demo.flowce.audit_main_memory import ROOT
from demo.flowce.probe_os_equation import guest


EXPECTED = bytes.fromhex("3fe417e811e40000")  # native sin(X), NUL token
EXPORTER = ROOT / "target/release/export_os_equation.exe"
EVIDENCE = ROOT / "demo/flowce/evidence"


def check_source(label: str, source_flash: pathlib.Path,
                 source_resource: pathlib.Path, source_log: pathlib.Path,
                 report_hash: str, out: pathlib.Path) -> dict[str, object]:
    if not source_flash.is_file() or not source_resource.is_file():
        raise RuntimeError(f"{label}: source flash/resource missing")
    if "guest resets=0" not in source_log.read_text(encoding="utf-8"):
        raise RuntimeError(f"{label}: source guest USB check did not pass")
    resource_raw = source_resource.read_bytes()
    resource = cbor2.loads(resource_raw)
    digest = hashlib.sha256(resource_raw).hexdigest()
    if (digest != report_hash or resource.get("metaData", {}).get("type") != 7 or
            resource.get("metaData", {}).get("flags") != 6 or
            resource.get("data") != EXPECTED):
        raise RuntimeError(f"{label}: source is not the checked sin(X) OS Y1")

    work = out / label
    work.mkdir(parents=True)
    cold_flash = work / "cold.flash"
    shutil.copyfile(source_flash, cold_flash)
    home = guest(work, "home", cold_flash, None, None, 1_250_000_000)
    cold_resource = work / "y1.cbor"
    read = subprocess.run(
        [str(EXPORTER), str(cold_flash), str(home), str(cold_resource),
         str(work / "usb.state"), "Y1"], cwd=ROOT, capture_output=True, text=True)
    (work / "usb.log").write_text(read.stdout + read.stderr, encoding="utf-8")
    if (read.returncode == 0 or 'Remote("NF")' not in read.stderr or
            cold_resource.exists()):
        raise RuntimeError(f"{label}: unexpected cold-boot Y1 read: {read.stderr}")
    return {
        "in_session_y1": "sin(X)",
        "in_session_resource_sha256": digest,
        "fresh_boot_usb": "NF",
        "fresh_boot_screen_sha256": hashlib.sha256(
            (work / "home.png").read_bytes()).hexdigest(),
        "fresh_boot_guest_resets": 0,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("flow_run", type=pathlib.Path,
                        help="run directory after --case sin export validation")
    parser.add_argument("native_probe", type=pathlib.Path,
                        help="work_dir printed by probe_os_equation_functions.py")
    args = parser.parse_args()
    flow = args.flow_run.resolve()
    native = args.native_probe.resolve()
    report = json.loads((EVIDENCE / "flowevo-os-equation-export-sin.json").read_text())
    tokens = json.loads((EVIDENCE / "flowevo-os-equation-functions.json").read_text())
    if report["resource_sha256"] != tokens["cases"]["sin"]["resource_sha256"]:
        raise RuntimeError("FlowEVO and native editor sin(X) resources differ")
    out = pathlib.Path(tempfile.mkdtemp(prefix="os-equation-persistence-",
                                        dir=ROOT / ".build/flowce"))
    checked = {
        "flowevo": check_source(
            "flowevo", flow / "os-equation-export-sin.flash",
            flow / "os-equation-export-sin-y1.cbor",
            flow / "os-equation-export-sin-usb.log",
            report["resource_sha256"], out),
        "native_editor": check_source(
            "native-editor", native / "sin.flash", native / "sin.cbor",
            native / "sin-export.log",
            tokens["cases"]["sin"]["resource_sha256"], out),
    }
    result = {
        "firmware_version": "7.1.0.4421",
        "emulator_only": True,
        "physical_hardware_tested": False,
        "fresh_boot_method": "same flash, no saved RAM state",
        "cases": checked,
    }
    (EVIDENCE / "flowevo-os-equation-cold-boot.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    print(f"work_dir: {out}")


if __name__ == "__main__":
    main()
