"""Create an Evo OS Y1 in the guest editor and inspect its native RAM record."""

from __future__ import annotations

import hashlib
import json
import pathlib
import re
import subprocess
import sys
import tempfile

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cbor2

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT

BASE = ROOT / ".build/flowce"
EVIDENCE = ROOT / "demo/flowce/evidence"
DATA = bytes.fromhex("17e82ce403e428e402e40000")  # X²+1, NUL token


def checked(command: list[str], log: pathlib.Path) -> str:
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    output = result.stdout + result.stderr
    log.write_text(output, encoding="utf-8")
    if result.returncode:
        raise RuntimeError(f"{log.name}: {output[-1000:]}")
    return output


def guest(out: pathlib.Path, name: str, flash: pathlib.Path,
          previous: pathlib.Path | None, keys: str | None, cycles: int) -> pathlib.Path:
    state = out / f"{name}.state"
    command = [str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
               "--max-cycles", str(cycles), "--save-state", str(state),
               "--screenshot", str(out / f"{name}.png")]
    if previous:
        command += ["--load-state", str(previous)]
    if keys:
        command += ["--keys", keys]
    output = checked(command, out / f"{name}.log")
    if "resets: 0 (" not in output or not (out / f"{name}.png").is_file():
        raise RuntimeError(f"{name}: guest reset or no screen")
    return state


def main() -> None:
    BASE.mkdir(parents=True, exist_ok=True)
    out = pathlib.Path(tempfile.mkdtemp(prefix="os-equation-", dir=BASE))
    flash = out / "equation.flash"
    checked([str(CLI), "provision", str(BUNDLE), "--flash-file", str(flash)],
            out / "provision.log")
    home = guest(out, "home", flash, None, None, 1_250_000_000)
    edit = guest(out, "yequ", flash, home, "yequ wait=500", 300_000_000)
    created = guest(out, "y1-created", flash, edit,
                    "xton square add 1 enter wait=500", 400_000_000)
    checked(["cargo", "build", "--release", "--bin", "probe_os_equation",
             "--bin", "trace_os_equation_lookup", "--bin",
             "probe_os_equation_lookup"], out / "build.log")
    exported = out / "y1.cbor"
    probe = checked([str(ROOT / "target/release/probe_os_equation.exe"),
                     str(flash), str(created), str(exported),
                     str(out / "y1-export.state")], out / "probe.log")
    resource = cbor2.loads(exported.read_bytes())
    if (resource.get("metaData", {}).get("type") != 7 or
            resource["metaData"].get("name") != bytes.fromhex("40e80000") or
            resource.get("arraylen") != 6 or resource.get("size") != 12 or
            resource.get("data") != DATA or "guest resets=0" not in probe):
        raise RuntimeError("guest Y1 export differs from controlled X²+1 equation")
    before = re.search(r"Y1 token matches before USB: \[\s*(0x[0-9a-f]+),\s*\]", probe)
    if not before:
        raise RuntimeError("guest Y1 RAM token record absent or ambiguous")
    trace = checked([str(ROOT / "target/release/trace_os_equation_lookup.exe"),
                     str(flash), str(created), str(out / "lookup.flash"),
                     str(out / "lookup.state")], out / "lookup.log")
    hit = re.search(r"Y1 name read pc=(0x[0-9a-f]+) addr=(0x[0-9a-f]+)", trace)
    if not hit or int(hit[2], 16) != int(before[1], 16) - 20:
        raise RuntimeError("guest firmware did not read the Y1 name beside token data")
    direct = checked([str(ROOT / "target/release/probe_os_equation_lookup.exe"),
                      str(flash), str(created)], out / "direct-lookup.log")
    lookup = re.search(r"lookup=(0x[0-9a-f]+) handle=(0x[0-9a-f]+) "
                       r"object=(0x[0-9a-f]+) data=(0x[0-9a-f]+) "
                       r"tokens=(\d+) guest resets=(\d+)", direct)
    if (not lookup or lookup[1] != "0x004578e0" or
            lookup[4] != before[1] or lookup[5] != "6" or lookup[6] != "0"):
        raise RuntimeError("direct firmware lookup did not return the controlled Y1 object")
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    retained = EVIDENCE / "flowevo-os-equation-y1.cbor"
    retained.write_bytes(exported.read_bytes())
    report = {
        "firmware_version": "7.1.0.4421",
        "emulator_only": True,
        "physical_hardware_tested": False,
        "guest_ui_created": "Y1=X^2+1",
        "guest_usb_export": True,
        "resource_sha256": hashlib.sha256(exported.read_bytes()).hexdigest(),
        "resource_type": 7,
        "resource_name_token": resource["metaData"]["name"].hex(),
        "token_words": resource["arraylen"],
        "data_hex": DATA.hex(),
        "ram_token_address": before[1],
        "firmware_name_read_pc": hit[1],
        "firmware_name_read_address": hit[2],
        "firmware_lookup_entry": lookup[1],
        "lookup_handle": lookup[2],
        "lookup_object": lookup[3],
        "lookup_token_count": int(lookup[5]),
        "guest_reset_count": 0,
        "y1_screen_sha256": hashlib.sha256((out / "y1-created.png").read_bytes()).hexdigest(),
    }
    (EVIDENCE / "flowevo-os-equation-probe.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"work_dir: {out}")


if __name__ == "__main__":
    main()
