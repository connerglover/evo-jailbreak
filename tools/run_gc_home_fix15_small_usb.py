"""Run explicit short GCFIXB stages over the connected Evo serial port.

Each requested stage must be adjacent in the manifest. The tool verifies the
OS, packaged bytes, an otherwise empty RAM Python directory, File Manager
selection, and the native success line before deleting the temporary script.
It stops on a mismatch and preserves screenshots in .build/usb-control.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time

from PIL import Image, ImageChops

from audit_launcher_registry import ROOT


CONTROL = ROOT / ".build/usb-control"
PYTHON = CONTROL / "venv/Scripts/python.exe"
CLIENT = CONTROL / "evo_usb.py"
CLIENT_SHA256 = "4ba00fb0ca7501ab535b112dfa64f7fd69da1146ebbc9a0b6598fcd63353accf"
MANIFEST = ROOT / "deliver/GcHomeFix15Small/manifest.json"
FILE_MANAGER_REFERENCE = CONTROL / "before-gb1a.png"
NATIVE42_REFERENCE = CONTROL / "after-gb1a.png"


def call(*args: str) -> str:
    env = os.environ.copy()
    env["EVO_USB_SERIAL"] = "COM4"
    result = subprocess.run([str(PYTHON), str(CLIENT), *args],
                            capture_output=True, text=True, env=env,
                            timeout=30)
    if result.returncode:
        raise RuntimeError(f"USB command {args[0]} failed: {result.stderr.strip()}")
    return result.stdout


def screenshot(path: Path) -> Image.Image:
    try:
        call("--screenshot", str(path))
    except subprocess.TimeoutExpired:
        # Screenshot is read-only. A transient USB timeout after a stage ran
        # must not cause the writer to run a second time.
        time.sleep(5)
        call("--screenshot", str(path))
    return Image.open(path).convert("RGB")


def ram_python_names() -> list[str]:
    directory = call("--list-files")
    names = []
    for line in directory.splitlines():
        if re.search(r"type=\s*15\s+size=\s*\d+\s+RAM$", line):
            names.append(line.split()[0])
    return names


def run_stage(stage: dict, index: int) -> dict:
    name = Path(stage["program"]).stem
    program = ROOT / stage["program"]
    if hashlib.sha256(program.read_bytes()).hexdigest() != stage["program_sha256"]:
        raise RuntimeError(f"{name}: packaged SHA-256 mismatch")
    if ram_python_names():
        raise RuntimeError(f"{name}: clear other temporary RAM Python programs first")
    print(call(str(program), name).strip(), flush=True)
    if ram_python_names() != [name]:
        raise RuntimeError(f"{name}: transfer did not leave exactly one RAM Python program")
    call("--keys", "0x1F", "0x01", "0x09")  # PRGM, Down, Enter
    time.sleep(3)
    selected_path = CONTROL / f"{index:02d}-{name}-selected.png"
    selected = screenshot(selected_path)
    reference = Image.open(FILE_MANAGER_REFERENCE).convert("RGB")
    if (ImageChops.difference(selected.crop((0, 0, 125, 23)),
                             reference.crop((0, 0, 125, 23))).getbbox() is not None or
            selected.getpixel((5, 40)) != reference.getpixel((5, 40))):
        raise RuntimeError(f"{name}: File Manager is not ready with the sole program selected")
    call("--key", "0x35")  # Y= Run softkey
    time.sleep(2)
    result_path = CONTROL / f"{index:02d}-{name}-result.png"
    result = screenshot(result_path)
    expected = Image.open(NATIVE42_REFERENCE).convert("RGB")
    if ImageChops.difference(result.crop((0, 100, 120, 112)),
                             expected.crop((0, 100, 120, 112))).getbbox() is not None:
        raise RuntimeError(f"{name}: native result differs; inspect {result_path}")
    print(f"{name}: NATIVE 42 crop matched", flush=True)
    print(call("--delete-file", name, "15").strip(), flush=True)
    if ram_python_names():
        raise RuntimeError(f"{name}: RAM Python cleanup did not complete")
    return {"name": name, "program_sha256": stage["program_sha256"],
            "result_screenshot": str(result_path), "native_result": 42}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stages", nargs="+", help="contiguous GB1A..GB3D, GBR, GBT, GBH stage names")
    args = parser.parse_args()
    if hashlib.sha256(CLIENT.read_bytes()).hexdigest() != CLIENT_SHA256:
        raise RuntimeError("local serial client differs from reviewed upstream bytes")
    if not FILE_MANAGER_REFERENCE.exists() or not NATIVE42_REFERENCE.exists():
        raise RuntimeError("hardware screen references are missing")
    info = call("--get-info")
    if "pkg-version: 7.1.0.4421" not in info:
        raise RuntimeError("connected calculator OS differs from pinned version")
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    stages = manifest["stages"] + manifest["next_stages"]
    names = [Path(stage["program"]).stem for stage in stages]
    requested = [name.upper() for name in args.stages]
    if not requested or requested[0] not in names:
        parser.error("first stage is not in the short package")
    start = names.index(requested[0])
    if requested != names[start:start + len(requested)]:
        parser.error("stages must be contiguous and in manifest order")
    journal = CONTROL / "gc-home-fix15-small-hardware.jsonl"
    for offset, name in enumerate(requested):
        result = run_stage(stages[start + offset], start + offset)
        with journal.open("a", encoding="utf-8") as file:
            file.write(json.dumps(result) + "\n")


if __name__ == "__main__":
    main()
