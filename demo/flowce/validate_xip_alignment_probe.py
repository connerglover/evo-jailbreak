"""Check the read-only Archive alignment kit through emulator guest USB."""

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

from PIL import Image

from demo.flowce.audit_main_memory import BUNDLE, ROOT

sys.path.insert(0, str(ROOT / "tools"))
from pack_module import package

EMU = ROOT.parent / "ti84evo-emu" / "target/release"
KEYS = "on wait=300 right right right down down enter wait=300 enter wait=600"
# Reviewed Python console crops for NATIVE 40, NATIVE 1, NATIVE 41.
CONSOLE_CROP_SHA = {
    "aligned": "ad85348a6b04d8ba34023f3890ec52832b96bad5de87dd2d001b3d0598e34310",
    "missing": "3b92f9320c3cf8347a6e12defc0652b398bb7c165e34bf80f7df96deeb9559ec",
    "shifted": "639552a1744b84e17d63b3c86bcca48b245d764404c5f4c9a768fcde33f5cf5d",
}


def checked(command: list[str], log: pathlib.Path) -> str:
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    output = result.stdout + result.stderr
    log.write_text(output)
    if result.returncode:
        raise RuntimeError(f"guest command failed: {log}: {output[-500:]}")
    return output


def case(out: pathlib.Path, label: str, program: pathlib.Path,
         module: pathlib.Path | None, image: bytes) -> dict:
    flash = out / f"{label}.flash"
    flash.unlink(missing_ok=True)
    checked([str(EMU / "evo-cli.exe"), "provision", str(BUNDLE),
             "--flash-file", str(flash)], out / f"{label}-provision.log")
    if module is not None:
        checked([str(EMU / "send_native.exe"), str(BUNDLE), str(flash),
                 str(module), str(out / f"{label}-module.state")],
                out / f"{label}-module.log")
    sent = out / f"{label}-sent.state"
    checked([str(EMU / "evo-jailbreak.exe"), str(BUNDLE), str(flash),
             str(program), "XIPALN", str(sent)],
            out / f"{label}-python.log")
    raw = flash.read_bytes()[16:]
    offset = raw.find(image)
    if (offset >= 0) != (module is not None):
        raise RuntimeError(f"unexpected Archive image count in {label}")
    screenshot = out / f"{label}-result.png"
    output = checked([str(EMU / "evo-cli.exe"), "run", str(BUNDLE),
                      "--flash-file", str(flash), "--load-state", str(sent),
                      "--keys", KEYS, "--max-cycles", "700000000",
                      "--screenshot", str(screenshot), "--save-state",
                      str(out / f"{label}-result.state")],
                     out / f"{label}-result.log")
    if "stop: cycle-limit" not in output or "resets: 0 (" not in output:
        raise RuntimeError(f"guest UI failed: {label}: {output[-500:]}")
    with Image.open(screenshot) as image_view:
        crop = image_view.convert("RGB").crop((0, 95, 110, 116))
        crop_sha = hashlib.sha256(crop.tobytes()).hexdigest()
    if crop_sha != CONSOLE_CROP_SHA[label]:
        raise RuntimeError(f"{label} Python result changed: {screenshot}")
    return {"image_archive_offset": offset if module is not None else None,
            "image_address_modulo_4": offset % 4 if module is not None else None,
            "guest_usb_transfer": True,
            "guest_reset_count": 0,
            "screenshot_sha256": hashlib.sha256(screenshot.read_bytes()).hexdigest(),
            "console_crop_sha256": crop_sha}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kit", type=pathlib.Path,
                        default=ROOT / "deliver/FLOWALIGN")
    parser.add_argument("--output", type=pathlib.Path,
                        default=ROOT / ".build/flowce/xip-alignment-validation")
    args = parser.parse_args()
    kit = args.kit.resolve()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((kit / "manifest.json").read_text())
    transfer = json.loads((ROOT / "deliver/FLOWXFER/manifest.json").read_text())
    module = (ROOT / "deliver/FLOWXFER/GIACTXT.8mp2").read_bytes()
    start = transfer["image_offset_in_module"]
    image = module[start:start + transfer["image_bytes"]]
    program = kit / "XIPALN.py"
    if (hashlib.sha256(module).hexdigest() != manifest["module_sha256"] or
            hashlib.sha256(image).hexdigest() != manifest["image_sha256"] or
            hashlib.sha256(program.read_bytes()).hexdigest() !=
            manifest["python_sha256"]):
        raise RuntimeError("alignment kit hashes differ from full-image carrier")
    aligned = case(out, "aligned", program,
                   ROOT / "deliver/FLOWXFER/GIACTXT.8mp2", image)
    missing = case(out, "missing", program, None, image)
    mpy_start = transfer["mpy_offset_in_module"]
    mpy = module[mpy_start:mpy_start + transfer["mpy_bytes"]]
    shifted_module = out / "GIACTXT-shifted.8mp2"
    shifted_module.write_bytes(package("GIACTXT", mpy + bytes(3) + image + bytes(13)))
    shifted = case(out, "shifted", program, shifted_module, image)
    if (aligned["image_address_modulo_4"] != 0 or
            shifted["image_address_modulo_4"] != 1 or
            missing["image_archive_offset"] is not None):
        raise RuntimeError("alignment controls did not produce 0, absent, 1")
    report = {"firmware_version": "7.1.0.4421",
              "emulator_only": True,
              "physical_hardware_tested": False,
              "module_sha256": manifest["module_sha256"],
              "python_sha256": manifest["python_sha256"],
              "image_sha256": manifest["image_sha256"],
              "aligned": aligned, "missing": missing, "shifted": shifted,
              "visible_result": "aligned NATIVE 40; missing NATIVE 1; shifted NATIVE 41"}
    (out / "validate.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
