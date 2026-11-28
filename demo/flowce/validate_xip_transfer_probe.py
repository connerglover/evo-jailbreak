"""Exercise the read-only full-image transfer kit through emulator guest USB."""

from __future__ import annotations

import pathlib
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)

import argparse
import hashlib
import json
import subprocess
from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools"))
from pack_module import package

ROOT = pathlib.Path(__file__).resolve().parents[2]
EMU = ROOT.parent / "ti84evo-emu" / "target" / "release"
BUNDLE = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
KEYS = "on wait=300 right right right down down enter wait=300 enter wait=600"
CONSOLE_CROP_SHA = {
    "present": "0300e45061e111a4ba0c30ebcd204cd13c4709fb9a69adc37bd179ae53e9ff01",
    "missing": "3b92f9320c3cf8347a6e12defc0652b398bb7c165e34bf80f7df96deeb9559ec",
    "unaligned": "0300e45061e111a4ba0c30ebcd204cd13c4709fb9a69adc37bd179ae53e9ff01",
}


def run(command: list[str], log: pathlib.Path) -> str:
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    output = result.stdout + result.stderr
    log.write_text(output)
    if result.returncode:
        raise RuntimeError(f"guest command failed: {log}: {output[-500:]}")
    return output


def case(kit: pathlib.Path, label: str, with_module: bool,
         image: bytes, module: pathlib.Path | None = None) -> dict:
    cli = str(EMU / "evo-cli.exe")
    native = str(EMU / "send_native.exe")
    sender = str(EMU / "evo-jailbreak.exe")
    flash = kit / f"{label}.flash"
    flash.unlink(missing_ok=True)
    run([cli, "provision", str(BUNDLE), "--flash-file", str(flash)],
        kit / f"{label}-provision.log")
    if with_module:
        run([native, str(BUNDLE), str(flash),
             str(module or kit / "GIACTXT.8mp2"),
             str(kit / f"{label}-module.state")],
            kit / f"{label}-module.log")
    sent = kit / f"{label}-sent.state"
    run([sender, str(BUNDLE), str(flash), str(kit / "XIPCHK.py"),
         "XIPCHK", str(sent)], kit / f"{label}-python.log")
    raw_flash = flash.read_bytes()[16:]
    offset = raw_flash.find(image)
    if (offset >= 0) != with_module or (with_module and
            raw_flash.find(image, offset + 1) >= 0):
        raise RuntimeError(f"unexpected Archive image count: {label}")
    screenshot = kit / f"{label}-result.png"
    output = run([cli, "run", str(BUNDLE), "--flash-file", str(flash),
                  "--load-state", str(sent), "--keys", KEYS,
                  "--max-cycles", "700000000", "--screenshot", str(screenshot),
                  "--save-state", str(kit / f"{label}-result.state")],
                 kit / f"{label}-result.log")
    if "stop: cycle-limit" not in output or "resets: 0 (" not in output:
        raise RuntimeError(f"guest UI failed: {label}: {output[-500:]}")
    with Image.open(screenshot) as image_view:
        crop = image_view.convert("RGB").crop((0, 95, 110, 116))
        crop_sha = hashlib.sha256(crop.tobytes()).hexdigest()
    if crop_sha != CONSOLE_CROP_SHA[label]:
        raise RuntimeError(f"unexpected {label} Python console output: {screenshot}")
    return {"image_archive_offset": offset if with_module else None,
            "guest_usb_transfer": True, "guest_reset_count": 0,
            "screenshot_sha256": hashlib.sha256(screenshot.read_bytes()).hexdigest(),
            "console_crop_sha256": crop_sha}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit", type=pathlib.Path)
    args = parser.parse_args()
    kit = args.kit.resolve()
    manifest = json.loads((kit / "manifest.json").read_text())
    module = (kit / "GIACTXT.8mp2").read_bytes()
    start = manifest["image_offset_in_module"]
    image = module[start:start + manifest["image_bytes"]]
    if (hashlib.sha256(module).hexdigest() != manifest["module_sha256"] or
            hashlib.sha256(image).hexdigest() != manifest["image_sha256"] or
            hashlib.sha256((kit / "XIPCHK.py").read_bytes()).hexdigest() !=
            manifest["python_sha256"]):
        raise RuntimeError("kit hash mismatch")
    positive = case(kit, "present", True, image)
    negative = case(kit, "missing", False, image)
    mpy_start = manifest["mpy_offset_in_module"]
    mpy = module[mpy_start:mpy_start + manifest["mpy_bytes"]]
    shifted_module = kit / "GIACTXT-unaligned.8mp2"
    shifted_module.write_bytes(package("GIACTXT", mpy + bytes(3) + image + bytes(13)))
    unaligned = case(kit, "unaligned", True, image, shifted_module)
    if unaligned["image_archive_offset"] % 4 == 0:
        raise RuntimeError("shifted image unexpectedly word-aligned")
    if positive["screenshot_sha256"] == negative["screenshot_sha256"]:
        raise RuntimeError("checker screen did not change when image was absent")
    result = {"firmware_version": "7.1.0.4421", "emulator_only": True,
              "module_sha256": manifest["module_sha256"],
              "python_sha256": manifest["python_sha256"],
              "image_sha256": manifest["image_sha256"],
              "present": positive, "missing": negative, "unaligned": unaligned,
              "visible_result": "present NATIVE 42; missing NATIVE 1; unaligned NATIVE 42"}
    (kit / "validate.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
