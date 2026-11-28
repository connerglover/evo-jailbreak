"""Build a one-call FlowEVO image variant to isolate the physical splash reset."""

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
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools"))

from pack_module import package

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEMO = pathlib.Path(__file__).resolve().parent
TRANSFER = ROOT / "deliver/FLOWXFER"
OLD_CALL = bytes.fromhex("f3 f7 86 fe")  # BL focus_splash_exit at 0x00f1df68
NOP_PAIR = bytes.fromhex("00 bf 00 bf")
LINKED_CALL = 0x00f1df68
LINKED_ENTRY = 0x00ee2f60


def fnv32(data: bytes) -> int:
    value = 2166136261
    for byte in data:
        value = ((value ^ byte) * 16777619) & 0xffffffff
    return value


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    parser.add_argument("--output", type=pathlib.Path,
                        default=ROOT / "deliver/FLOWSKIP")
    args = parser.parse_args()
    run = args.run_dir.resolve()
    out = args.output.resolve()
    transfer = json.loads((TRANSFER / "manifest.json").read_text())
    carrier = (TRANSFER / transfer["module"]).read_bytes()
    start = transfer["image_offset_in_module"]
    original = carrier[start:start + transfer["image_bytes"]]
    mpy_start = transfer["mpy_offset_in_module"]
    mpy = carrier[mpy_start:mpy_start + transfer["mpy_bytes"]]
    if (hashlib.sha256(carrier).hexdigest() != transfer["module_sha256"] or
            hashlib.sha256(original).hexdigest() != transfer["image_sha256"] or
            (run / "attempt-0.bin").read_bytes() != original):
        raise RuntimeError("source image differs from the physically tried image")
    gap = start - mpy_start - len(mpy)
    matching_padding = [tail for tail in range(33) if
                        package("GIACTXT", mpy + bytes(gap) + original + bytes(tail)) == carrier]
    if len(matching_padding) != 1:
        raise RuntimeError("cannot reconstruct original carrier's padding")
    offset = LINKED_CALL - LINKED_ENTRY
    if original[offset:offset + 4] != OLD_CALL:
        raise RuntimeError("focus_splash_exit call bytes changed")
    modified = bytearray(original)
    modified[offset:offset + 4] = NOP_PAIR
    image = bytes(modified)
    out.mkdir(parents=True, exist_ok=True)
    module = out / "GIACSKP.8mp2"
    module.write_bytes(package("GIACSKP", mpy + bytes(gap) + image +
                               bytes(matching_padding[0])))
    module_image_offset = module.read_bytes().find(image)
    if module_image_offset < 0 or module.read_bytes().find(image, module_image_offset + 1) >= 0:
        raise RuntimeError("diagnostic carrier does not contain one image")
    source = (DEMO / "xip_scan_hook_template.c").read_text(encoding="ascii")
    values = {"__IMAGE_BYTES__": str(len(image)),
              "__IMAGE_HASH__": f"0x{fnv32(image):08x}"}
    for index in range(4):
        values[f"__SIG{index}__"] = (
            f"0x{int.from_bytes(image[4*index:4*index+4], 'little'):08x}")
    for key, value in values.items():
        source = source.replace(key, value)
    hook = out / "skiprun.c"
    hook.write_text(source, encoding="ascii")
    program = out / "SKIPRUN.py"
    subprocess.run([sys.executable, str(ROOT / "tools/build.py"),
                    str(hook), "--output", str(program)],
                   cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    payload = (out / "payload.bin").read_bytes()
    (out / "payload.o").unlink(missing_ok=True)
    if len(payload) > 4096:
        raise RuntimeError("diagnostic scanner exceeds 4 KiB")
    manifest = {"firmware_version": "7.1.0.4421",
                "diagnostic_only": True,
                "physical_hardware_tested": True,
                "physical_result": "NATIVE 42 and splash; pressing 5 caused RAM Cleared; normal Home returned",
                "purpose": "isolate focus_splash_exit from the first-key RAM reset",
                "source_image_sha256": transfer["image_sha256"],
                "patched_call_linked_address": f"0x{LINKED_CALL:08x}",
                "patched_image_offset": offset,
                "old_thumb_bytes": OLD_CALL.hex(),
                "new_thumb_bytes": NOP_PAIR.hex(),
                "image_bytes": len(image),
                "image_sha256": hashlib.sha256(image).hexdigest(),
                "image_fnv32": f"0x{fnv32(image):08x}",
                "module": module.name,
                "module_sha256": hashlib.sha256(module.read_bytes()).hexdigest(),
                "image_offset_in_module": module_image_offset,
                "installer": program.name,
                "installer_sha256": hashlib.sha256(program.read_bytes()).hexdigest(),
                "scanner_bytes": len(payload)}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
