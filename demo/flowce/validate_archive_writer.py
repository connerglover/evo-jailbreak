"""Reproduce native OS Archive writes through the Evo Python guest path.

Requires the sibling ti84evo-emu checkout, Arm GNU tools, Cargo, and cbor2.
The fixed FLTMP list is a diagnostic; no file or physical-hardware API is claimed.
"""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)

import cbor2

ROOT = pathlib.Path(__file__).resolve().parents[2]
EMU = ROOT.parent / "ti84evo-emu"
BUNDLE = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
sys.path.insert(0, str(ROOT / "tools"))
from validate_launcher_hook import check_firmware

NAME = bytes.fromhex("36 e8 05 e8 0b e8 13 e8 0c e8 0f e8")
PREFIX = bytes.fromhex("00 00 00 00 02 06 00 00")
BODY = bytes.fromhex(
    "02 01 02 00 08 00 00 00 e5 00 11 00 01 00 1f 00 "
    "2a 00 01 00 1f 00 d9 00 00 00 00 00"
)
LIST_DATA = BODY[8:-2]
URI = "hh01/xfr/var?name=%EE%A0%B6%EE%A0%85%EE%A0%8B%EE%A0%93%EE%A0%8C%EE%A0%8F&type=1"


def run(args: list[str], cwd: pathlib.Path, env: dict[str, str] | None = None) -> str:
    result = subprocess.run(args, cwd=cwd, env=env, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f"{' '.join(args)}\n{result.stdout}\n{result.stderr}")
    return result.stdout + result.stderr


def main() -> None:
    check_firmware(BUNDLE)
    out = pathlib.Path(tempfile.mkdtemp(prefix="archive-writer-", dir=ROOT / ".build/flowce"))
    env = os.environ.copy()
    env["CARGO_TARGET_DIR"] = str(EMU / "target")
    run(["cargo", "build", "--release", "-p", "evo-cli"], EMU, env)
    run(["cargo", "build", "--release", "--bin", "evo-jailbreak"], ROOT, env)
    cli = str(EMU / "target/release/evo-cli.exe")
    sender = str(EMU / "target/release/evo-jailbreak.exe")
    source = ROOT / "demo/flowce/probe_archive_writer.S"
    program = out / "ARCWRIT.py"
    run([sys.executable, "tools/build.py", str(source), "--output", str(program)], ROOT)
    flash = out / "calc.flash"
    run([cli, "provision", "--flash-file", str(flash), str(BUNDLE)], ROOT)
    run([sender, str(BUNDLE), str(flash), str(program), "ARCWRIT", str(out / "sent.state")], ROOT)
    guest = run([
        cli, "run", str(BUNDLE), "--flash-file", str(flash),
        "--load-state", str(out / "sent.state"),
        "--keys", "on wait=300 right right right down down enter wait=300 enter wait=600",
        "--trace-range", "0044bc9e..0044bce0",
        "--screenshot", str(out / "native-run.png"),
        "--save-state", str(out / "native-run.state"),
        "--max-cycles", "2000000000",
    ], ROOT)
    (out / "native-trace.txt").write_text(guest, encoding="utf-8")
    if not re.search(r"resets: 0 \(system resets", guest):
        raise RuntimeError("native run reset the guest")
    calls = {"create": guest.count("N 0044bcc6:"),
             "write": guest.count("N 0044bcbc:")}
    if calls != {"create": 1, "write": 2}:
        raise RuntimeError(f"Archive service trace mismatch: {calls}")
    record = PREFIX + BODY
    stored = flash.read_bytes()
    if stored.count(record) != 1:
        raise RuntimeError(f"expected one complete fixed list record, found {stored.count(record)}")

    # Boot from the modified flash without loading the Python-run save state.
    run([cli, "run", str(BUNDLE), "--flash-file", str(flash),
         "--usb-get", "hh01/inf/res?name=directory&gotohome=1",
         "--usb-out", str(out / "fresh-directory.cbor")], ROOT)
    directory = cbor2.loads((out / "fresh-directory.cbor").read_bytes())
    entries = [item for item in directory["data"] if item.get("dispName") == b"FLTMP"]
    if len(entries) != 1 or entries[0].get("mem") is not True or entries[0].get("size") != 28:
        raise RuntimeError(f"fresh boot did not list one archived FLTMP: {entries}")
    run([cli, "run", str(BUNDLE), "--flash-file", str(flash),
         "--usb-get", URI, "--usb-out", str(out / "fresh-variable.cbor")], ROOT)
    variable = cbor2.loads((out / "fresh-variable.cbor").read_bytes())
    if variable.get("data") != LIST_DATA:
        raise RuntimeError("fresh-boot variable contents differ from 42,17 list payload")
    summary = {
        "os_version": "7.1.0.4421", "diagnostic_only": True,
        "native_thumb_bytes": (out / "payload.bin").stat().st_size,
        "archive_record_bytes": len(record),
        "archive_record_sha256": hashlib.sha256(record).hexdigest(),
        "native_service_calls": calls, "guest_resets": 0,
        "guest_usb_transfer": True, "fresh_boot_archive_listed": True,
        "fresh_boot_variable_readback": True, "flowevo_session_persistence": False,
        "physical_hardware": "untested", "evidence_dir": str(out),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
