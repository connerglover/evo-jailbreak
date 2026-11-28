"""Build a read-only Archive alignment checker for the physically transferred image."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import subprocess
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEMO = pathlib.Path(__file__).resolve().parent
TRANSFER = ROOT / "deliver/FLOWXFER"


def fnv32(data: bytes) -> int:
    value = 2166136261
    for byte in data:
        value = ((value ^ byte) * 16777619) & 0xffffffff
    return value


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=pathlib.Path,
                        default=ROOT / "deliver/FLOWALIGN")
    args = parser.parse_args()
    out = args.output.resolve()
    transfer = json.loads((TRANSFER / "manifest.json").read_text())
    module = (TRANSFER / "GIACTXT.8mp2").read_bytes()
    start = transfer["image_offset_in_module"]
    image = module[start:start + transfer["image_bytes"]]
    if (hashlib.sha256(module).hexdigest() != transfer["module_sha256"] or
            hashlib.sha256(image).hexdigest() != transfer["image_sha256"] or
            fnv32(image) != int(transfer["image_fnv32"], 16)):
        raise RuntimeError("the previously tested full-image carrier changed")
    source = (DEMO / "xip_alignment_probe.c.in").read_text(encoding="ascii")
    values = {"__IMAGE_BYTES__": str(len(image)),
              "__IMAGE_HASH__": f"0x{fnv32(image):08x}"}
    for index in range(4):
        values[f"__SIG{index}__"] = (
            f"0x{int.from_bytes(image[4*index:4*index+4], 'little'):08x}")
    for key, value in values.items():
        source = source.replace(key, value)
    out.mkdir(parents=True, exist_ok=True)
    native_source = out / "xip_align.c"
    native_source.write_text(source, encoding="ascii")
    program = out / "XIPALN.py"
    subprocess.run([sys.executable, str(ROOT / "tools/build.py"),
                    str(native_source), "--output", str(program)],
                   cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    payload = (out / "payload.bin").read_bytes()
    if len(payload) > 4096:
        raise RuntimeError("alignment checker exceeds the four KiB native limit")
    manifest = {"firmware_version": "7.1.0.4421",
                "physical_hardware_tested": False,
                "purpose": "read-only image-address alignment probe",
                "reuses_module": "deliver/FLOWXFER/GIACTXT.8mp2",
                "module_sha256": transfer["module_sha256"],
                "image_bytes": len(image),
                "image_sha256": transfer["image_sha256"],
                "image_fnv32": transfer["image_fnv32"],
                "python_program": program.name,
                "python_sha256": hashlib.sha256(program.read_bytes()).hexdigest(),
                "native_payload_bytes": len(payload),
                "native_payload_sha256": hashlib.sha256(payload).hexdigest(),
                "result": "NATIVE 40..43 means image address modulo 4 is 0..3",
                "missing_result": "NATIVE 1",
                "ambiguous_result": "NATIVE 2"}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
