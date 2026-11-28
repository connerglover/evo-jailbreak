"""Package the KEYRUN checkpoint with only its ON interrupt install bypassed."""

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
LINKED_BRANCH = 0x010688b2
LINKED_AFTER_INSTALL = 0x010688c0
OLD = bytes.fromhex("43 d0")  # beq.n ON hook installation
NEW = bytes.fromhex("05 e0")  # b.n to startup with the hook untouched


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=pathlib.Path,
                        default=ROOT / "deliver/FLOWNOI")
    args = parser.parse_args()
    out = args.output.resolve()
    source = json.loads((SOURCE / "manifest.json").read_text())
    source_module = (SOURCE / source["module"]).read_bytes()
    image_at = source["image_offset_in_module"]
    image = source_module[image_at:image_at + source["image_bytes"]]
    if (hashlib.sha256(source_module).hexdigest() != source["module_sha256"] or
            hashlib.sha256(image).hexdigest() != source["image_sha256"] or
            image[LINKED_BRANCH - LINKED_ENTRY:LINKED_BRANCH - LINKED_ENTRY + 2] != OLD or
            LINKED_BRANCH + 4 + 2 * (int.from_bytes(NEW, "little") & 0x7ff) !=
            LINKED_AFTER_INSTALL):
        raise RuntimeError("pinned KEYRUN image or ON install branch differs")
    modified = bytearray(image)
    modified[LINKED_BRANCH - LINKED_ENTRY:LINKED_BRANCH - LINKED_ENTRY + 2] = NEW
    result = bytes(modified)

    transfer = json.loads((ROOT / "deliver/FLOWXFER/manifest.json").read_text())
    mpy_at = transfer["mpy_offset_in_module"]
    mpy_size = transfer["mpy_bytes"]
    mpy = source_module[mpy_at:mpy_at + mpy_size]
    gap = image_at - mpy_at - mpy_size
    padding = [n for n in range(33) if package("GIACKEY", mpy + bytes(gap) +
                                               image + bytes(n)) == source_module]
    if len(padding) != 1:
        raise RuntimeError("cannot reconstruct KEYRUN module")
    out.mkdir(parents=True, exist_ok=True)
    module = out / "GIACNOI.8mp2"
    module.write_bytes(package("GIACNOI", mpy + bytes(gap) + result +
                               bytes(padding[0])))
    if module.read_bytes().find(result) != image_at:
        raise RuntimeError("patched image moved inside module")

    template = (ROOT / "demo/flowce/xip_scan_hook_template.c").read_text(encoding="ascii")
    values = {"__IMAGE_BYTES__": str(len(result)),
              "__IMAGE_HASH__": f"0x{fnv32(result):08x}"}
    for index in range(4):
        values[f"__SIG{index}__"] = (
            f"0x{int.from_bytes(result[4*index:4*index+4], 'little'):08x}")
    for key, value in values.items():
        template = template.replace(key, value)
    source_path = out / "noirun.c"
    source_path.write_text(template, encoding="ascii")
    program = out / "NOIRUN.py"
    subprocess.run([sys.executable, str(ROOT / "tools/build.py"), str(source_path),
                    "--output", str(program)], cwd=ROOT, check=True,
                   stdout=subprocess.DEVNULL)
    scanner = (out / "payload.bin").read_bytes()
    (out / "payload.o").unlink(missing_ok=True)
    if len(scanner) > 4096:
        raise RuntimeError("no-ON scanner exceeds 4 KiB")
    report = {
        "firmware_version": "7.1.0.4421",
        "diagnostic_only": True,
        "physical_hardware_tested": False,
        "purpose": "isolate the separate ON IRQ hook from the first-key reset",
        "source_image_sha256": source["image_sha256"],
        "linked_branch_address": f"0x{LINKED_BRANCH:08x}",
        "linked_after_install_address": f"0x{LINKED_AFTER_INSTALL:08x}",
        "linked_key_branch_address": source["linked_branch_address"],
        "linked_key_epilogue_address": source["linked_epilogue_address"],
        "old_thumb_bytes": OLD.hex(),
        "new_thumb_bytes": NEW.hex(),
        "image_bytes": len(result),
        "image_sha256": hashlib.sha256(result).hexdigest(),
        "image_fnv32": f"0x{fnv32(result):08x}",
        "module": module.name,
        "module_sha256": hashlib.sha256(module.read_bytes()).hexdigest(),
        "image_offset_in_module": image_at,
        "installer": program.name,
        "installer_sha256": hashlib.sha256(program.read_bytes()).hexdigest(),
        "scanner_bytes": len(scanner),
    }
    (out / "manifest.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
