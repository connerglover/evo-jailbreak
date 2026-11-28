"""Build a controlled FlowEVO image that exits after the first splash key."""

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
SOURCE = ROOT / "deliver/FLOWSKIP"
LINKED_ENTRY = 0x00ee2f60
LINKED_BRANCH = 0x00f1f456
LINKED_EPILOGUE = 0x00f1f4e0
OLD_CALL = bytes.fromhex("c9 f7 39 fd")  # BL answer_simplify
BRANCH_AND_NOP = bytes.fromhex("43 e0 00 bf")  # B 0x00f1f4e0; NOP


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=pathlib.Path,
                        default=ROOT / "deliver/FLOWEND")
    args = parser.parse_args()
    out = args.output.resolve()
    previous = json.loads((SOURCE / "manifest.json").read_text())
    carrier = (SOURCE / previous["module"]).read_bytes()
    image_at = previous["image_offset_in_module"]
    image_size = previous["image_bytes"]
    image = carrier[image_at:image_at + image_size]
    if (hashlib.sha256(carrier).hexdigest() != previous["module_sha256"] or
            hashlib.sha256(image).hexdigest() != previous["image_sha256"]):
        raise RuntimeError("splash-bypass source differs from the tested image")
    offset = LINKED_BRANCH - LINKED_ENTRY
    epilogue = LINKED_EPILOGUE - LINKED_ENTRY
    if (image[offset:offset + 4] != OLD_CALL or
            image[epilogue:epilogue + 2] != bytes.fromhex("28 46") or
            LINKED_EPILOGUE - (LINKED_BRANCH + 4) !=
            ((int.from_bytes(BRANCH_AND_NOP[:2], "little") & 0x7ff) << 1)):
        raise RuntimeError("post-splash call, epilogue, or branch encoding changed")
    modified = bytearray(image)
    modified[offset:offset + 4] = BRANCH_AND_NOP
    result = bytes(modified)

    # Reuse the exact MPY carrier prefix/padding from the physical trial.
    source_transfer = json.loads((ROOT / "deliver/FLOWXFER/manifest.json").read_text())
    mpy_at = source_transfer["mpy_offset_in_module"]
    mpy_size = source_transfer["mpy_bytes"]
    mpy = carrier[mpy_at:mpy_at + mpy_size]
    gap = image_at - mpy_at - mpy_size
    padding = [n for n in range(33) if package("GIACSKP", mpy + bytes(gap) +
                                                image + bytes(n)) == carrier]
    if len(padding) != 1:
        raise RuntimeError("cannot reconstruct previous carrier")
    out.mkdir(parents=True, exist_ok=True)
    module = out / "GIACEND.8mp2"
    module.write_bytes(package("GIACEND", mpy + bytes(gap) + result +
                               bytes(padding[0])))
    module_at = module.read_bytes().find(result)
    if module_at != image_at or module.read_bytes().find(result, module_at + 1) >= 0:
        raise RuntimeError("checkpoint carrier image offset changed")

    source = (ROOT / "demo/flowce/xip_scan_hook_template.c").read_text(encoding="ascii")
    replacements = {"__IMAGE_BYTES__": str(len(result)),
                    "__IMAGE_HASH__": f"0x{fnv32(result):08x}"}
    for index in range(4):
        replacements[f"__SIG{index}__"] = (
            f"0x{int.from_bytes(result[4*index:4*index+4], 'little'):08x}")
    for key, value in replacements.items():
        source = source.replace(key, value)
    hook = out / "endrun.c"
    hook.write_text(source, encoding="ascii")
    installer = out / "ENDRUN.py"
    subprocess.run([sys.executable, str(ROOT / "tools/build.py"), str(hook),
                    "--output", str(installer)], cwd=ROOT, check=True,
                   stdout=subprocess.DEVNULL)
    native = (out / "payload.bin").read_bytes()
    (out / "payload.o").unlink(missing_ok=True)
    if len(native) > 4096:
        raise RuntimeError("checkpoint scanner exceeds 4 KiB")
    report = {"firmware_version": "7.1.0.4421", "diagnostic_only": True,
              "physical_hardware_tested": True,
              "physical_result": "owner reported another RAM reset during FLOWEND checkpoint; preceding screens not separately specified",
              "purpose": "return from main1 immediately after restore_session",
              "source_image_sha256": previous["image_sha256"],
              "linked_branch_address": f"0x{LINKED_BRANCH:08x}",
              "linked_epilogue_address": f"0x{LINKED_EPILOGUE:08x}",
              "patched_image_offset": offset,
              "old_thumb_bytes": OLD_CALL.hex(),
              "new_thumb_bytes": BRANCH_AND_NOP.hex(),
              "image_bytes": image_size,
              "image_sha256": hashlib.sha256(result).hexdigest(),
              "image_fnv32": f"0x{fnv32(result):08x}",
              "module": module.name,
              "module_sha256": hashlib.sha256(module.read_bytes()).hexdigest(),
              "image_offset_in_module": module_at,
              "installer": installer.name,
              "installer_sha256": hashlib.sha256(installer.read_bytes()).hexdigest(),
              "scanner_bytes": len(native)}
    (out / "manifest.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
