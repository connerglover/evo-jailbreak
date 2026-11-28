"""Build a diagnostic FlowEVO image that returns without waiting for a physical key."""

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
from demo.flowce.build_splash_exit_isolation import fnv32

ROOT = pathlib.Path(__file__).resolve().parents[2]
SOURCE = ROOT / "deliver/FLOWKEY"
LINKED_ENTRY = 0x00ee2f60
LINKED_WAIT = 0x00f1df5a
LINKED_RETURN = 0x00f1df5e
OLD_CALL = bytes.fromhex("2b f0 59 fe")  # BL GetKey
TWO_NOPS = bytes.fromhex("00 bf 00 bf")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=pathlib.Path,
                        default=ROOT / "deliver/FLOWNOK")
    args = parser.parse_args()
    out = args.output.resolve()
    previous = json.loads((SOURCE / "manifest.json").read_text())
    carrier = (SOURCE / previous["module"]).read_bytes()
    image_at = previous["image_offset_in_module"]
    image_size = previous["image_bytes"]
    image = carrier[image_at:image_at + image_size]
    if (hashlib.sha256(carrier).hexdigest() != previous["module_sha256"] or
            hashlib.sha256(image).hexdigest() != previous["image_sha256"]):
        raise RuntimeError("first-key-return checkpoint source changed")
    offset = LINKED_WAIT - LINKED_ENTRY
    if (LINKED_RETURN != LINKED_WAIT + 4 or
            image[offset:offset + 4] != OLD_CALL or
            image[offset + 4:offset + 6] != bytes.fromhex("0a e0")):
        raise RuntimeError("GetKey call or post-key return branch changed")
    modified = bytearray(image)
    modified[offset:offset + 4] = TWO_NOPS
    result = bytes(modified)

    # Keep the same MPY prefix and image alignment as the physical checkpoint.
    transfer = json.loads((ROOT / "deliver/FLOWXFER/manifest.json").read_text())
    mpy_at = transfer["mpy_offset_in_module"]
    mpy_size = transfer["mpy_bytes"]
    mpy = carrier[mpy_at:mpy_at + mpy_size]
    gap = image_at - mpy_at - mpy_size
    padding = [n for n in range(33) if package("GIACKEY", mpy + bytes(gap) +
                                                image + bytes(n)) == carrier]
    if len(padding) != 1:
        raise RuntimeError("cannot reconstruct original carrier alignment")
    out.mkdir(parents=True, exist_ok=True)
    module = out / "GIACNOK.8mp2"
    module.write_bytes(package("GIACNOK", mpy + bytes(gap) + result +
                               bytes(padding[0])))
    if module.read_bytes().find(result) != image_at:
        raise RuntimeError("diagnostic image carrier offset changed")

    source = (ROOT / "demo/flowce/xip_scan_hook_template.c").read_text(encoding="ascii")
    replacements = {"__IMAGE_BYTES__": str(len(result)),
                    "__IMAGE_HASH__": f"0x{fnv32(result):08x}"}
    for index in range(4):
        replacements[f"__SIG{index}__"] = (
            f"0x{int.from_bytes(result[4*index:4*index+4], 'little'):08x}")
    for key, value in replacements.items():
        source = source.replace(key, value)
    hook = out / "nokrun.c"
    hook.write_text(source, encoding="ascii")
    installer = out / "NOKRUN.py"
    subprocess.run([sys.executable, str(ROOT / "tools/build.py"), str(hook),
                    "--output", str(installer)], cwd=ROOT, check=True,
                   stdout=subprocess.DEVNULL)
    native = (out / "payload.bin").read_bytes()
    (out / "payload.o").unlink(missing_ok=True)
    if len(native) > 4096:
        raise RuntimeError("no-key scanner exceeds 4 KiB")
    report = {
        "firmware_version": "7.1.0.4421",
        "diagnostic_only": True,
        "physical_hardware_tested": False,
        "purpose": "skip only the splash GetKey wait before the existing first-key return checkpoint",
        "source_image_sha256": previous["image_sha256"],
        "linked_call_address": f"0x{LINKED_WAIT:08x}",
        "linked_next_address": f"0x{LINKED_RETURN:08x}",
        "patched_image_offset": offset,
        "old_thumb_bytes": OLD_CALL.hex(),
        "new_thumb_bytes": TWO_NOPS.hex(),
        "image_bytes": image_size,
        "image_sha256": hashlib.sha256(result).hexdigest(),
        "image_fnv32": f"0x{fnv32(result):08x}",
        "module": module.name,
        "module_sha256": hashlib.sha256(module.read_bytes()).hexdigest(),
        "image_offset_in_module": image_at,
        "installer": installer.name,
        "installer_sha256": hashlib.sha256(installer.read_bytes()).hexdigest(),
        "scanner_bytes": len(native),
    }
    (out / "manifest.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
