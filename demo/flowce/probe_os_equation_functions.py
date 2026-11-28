"""Record native Evo OS Y1 function tokens entered through its graph editor."""

from __future__ import annotations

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

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT
from demo.flowce.probe_os_equation import checked, guest

CASES = {
    "sin": (0xe43f, "3fe417e811e40000"),
    "asin": (0xe440, "40e417e811e40000"),
    "cos": (0xe441, "41e417e811e40000"),
    "acos": (0xe442, "42e417e811e40000"),
    "tan": (0xe443, "43e417e811e40000"),
    "atan": (0xe444, "44e417e811e40000"),
    "ln": (0xe43b, "3be417e811e40000"),
    "sqrt": (0xe439, "39e403e411e40000"),
    "negative-sqrt": (0xe42e, "2ee439e403e411e40000"),
    "fraction": (0xe42b, "02e42be403e40000"),
    "pi": (0xe40d, "0de40000"),
    "exp": (0xe43c, "3ce410e417e811e411e40000"),
    # Evo's log key displays log10((X)) using a native log((X),10) token form.
    "log": (0xe43d, "3de410e410e417e811e411e417e402e401e411e40000"),
}


def main() -> None:
    base = ROOT / ".build/flowce"
    base.mkdir(parents=True, exist_ok=True)
    out = pathlib.Path(tempfile.mkdtemp(prefix="os-equation-functions-", dir=base))
    flash = out / "base.flash"
    checked([str(CLI), "provision", str(BUNDLE), "--flash-file", str(flash)],
            out / "provision.log")
    home = guest(out, "home", flash, None, None, 1_250_000_000)
    edit = guest(out, "yequ", flash, home, "yequ wait=500", 300_000_000)
    checked(["cargo", "build", "--release", "--bin", "export_os_equation"],
            out / "build.log")
    baseline = flash.read_bytes()
    exporter = ROOT / "target/release/export_os_equation.exe"
    evidence = ROOT / "demo/flowce/evidence"
    evidence.mkdir(parents=True, exist_ok=True)
    report = {"firmware_version": "7.1.0.4421", "emulator_only": True,
              "physical_hardware_tested": False, "cases": {}}
    for name, (token, data_hex) in CASES.items():
        case_flash = out / f"{name}.flash"
        case_flash.write_bytes(baseline)
        keys = ("2nd square 2 enter wait=500" if name == "sqrt" else
                "chs 2nd square 2 enter wait=500" if name == "negative-sqrt" else
                "1 div 2 enter wait=500" if name == "fraction" else
                "2nd div enter wait=500" if name == "pi" else
                "2nd ln xton rparen enter wait=500" if name == "exp" else
                f"2nd {name[1:]} xton rparen enter wait=500"
                if name in ("asin", "acos", "atan") else
                f"{name} xton rparen enter wait=500")
        state = guest(out, name, case_flash, edit, keys, 400_000_000)
        resource_path = out / f"{name}.cbor"
        output = checked([str(exporter), str(case_flash), str(state),
                          str(resource_path), str(out / f"{name}-export.state")],
                         out / f"{name}-export.log")
        resource = cbor2.loads(resource_path.read_bytes())
        expected = bytes.fromhex(data_hex)
        if (resource.get("metaData", {}).get("type") != 7 or
                resource["metaData"].get("name") != bytes.fromhex("40e80000") or
                resource.get("arraylen") != len(expected) // 2 or
                resource.get("size") != len(expected) or
                resource.get("data") != expected or "guest resets=0" not in output):
            raise RuntimeError(f"{name} export differs from expected OS tokens: {resource}")
        retained = evidence / f"flowevo-os-equation-{name}.cbor"
        shutil.copyfile(resource_path, retained)
        report["cases"][name] = {
            "input": ("log10((X))" if name == "log" else
                      "sqrt(2)" if name == "sqrt" else
                      "-sqrt(2)" if name == "negative-sqrt" else
                      "1/2" if name == "fraction" else
                      "pi" if name == "pi" else f"{name}(X)"),
            "token": f"0x{token:04x}",
            "data_hex": expected.hex(),
            "resource_sha256": hashlib.sha256(resource_path.read_bytes()).hexdigest(),
            "screen_sha256": hashlib.sha256((out / f"{name}.png").read_bytes()).hexdigest(),
            "guest_reset_count": 0,
        }
    y2_flash = out / "y2.flash"
    y2_flash.write_bytes(baseline)
    y2_state = guest(out, "y2", y2_flash, edit,
                     "down 2 enter wait=500", 400_000_000)
    y2_path = out / "y2.cbor"
    output = checked([str(exporter), str(y2_flash), str(y2_state),
                      str(y2_path), str(out / "y2-export.state"), "Y2"],
                     out / "y2-export.log")
    y2 = cbor2.loads(y2_path.read_bytes())
    if (y2.get("metaData", {}).get("type") != 7 or
            y2["metaData"].get("name") != bytes.fromhex("41e80000") or
            y2.get("arraylen") != 2 or y2.get("size") != 4 or
            y2.get("data") != bytes.fromhex("03e40000") or
            "guest resets=0" not in output):
        raise RuntimeError(f"Y2 export differs from controlled equation: {y2}")
    shutil.copyfile(y2_path, evidence / "flowevo-os-equation-y2.cbor")
    report["y2"] = {
        "input": "Y2=2", "name_token": "0xe841",
        "data_hex": "03e40000",
        "resource_sha256": hashlib.sha256(y2_path.read_bytes()).hexdigest(),
        "screen_sha256": hashlib.sha256((out / "y2.png").read_bytes()).hexdigest(),
        "guest_reset_count": 0,
    }
    y9_flash = out / "y9.flash"
    y9_flash.write_bytes(baseline)
    y9_state = guest(out, "y9", y9_flash, edit,
                     "down " * 8 + "9 enter wait=500", 500_000_000)
    y9_path = out / "y9.cbor"
    output = checked([str(exporter), str(y9_flash), str(y9_state),
                      str(y9_path), str(out / "y9-export.state"), "Y9"],
                     out / "y9-export.log")
    y9 = cbor2.loads(y9_path.read_bytes())
    if (y9.get("metaData", {}).get("type") != 7 or
            y9["metaData"].get("name") != bytes.fromhex("48e80000") or
            y9.get("arraylen") != 2 or y9.get("size") != 4 or
            y9.get("data") != bytes.fromhex("0ae40000") or
            "guest resets=0" not in output):
        raise RuntimeError(f"Y9 export differs from controlled equation: {y9}")
    shutil.copyfile(y9_path, evidence / "flowevo-os-equation-y9.cbor")
    report["y9"] = {
        "input": "Y9=9", "name_token": "0xe848",
        "data_hex": "0ae40000",
        "resource_sha256": hashlib.sha256(y9_path.read_bytes()).hexdigest(),
        "screen_sha256": hashlib.sha256((out / "y9.png").read_bytes()).hexdigest(),
        "guest_reset_count": 0,
    }
    (evidence / "flowevo-os-equation-functions.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"work_dir: {out}")


if __name__ == "__main__":
    main()
