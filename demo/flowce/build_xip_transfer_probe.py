"""Build a read-only full-image Archive transfer check for OS 7.1.0.4421."""

from __future__ import annotations

import pathlib
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)

import argparse
import hashlib
import json
import shutil
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEMO = pathlib.Path(__file__).resolve().parent


def fnv32(data: bytes) -> int:
    value = 2166136261
    for byte in data:
        value = ((value ^ byte) * 16777619) & 0xffffffff
    return value


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    parser.add_argument("--output", type=pathlib.Path, required=True)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    out = args.output.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    stress = json.loads((run / "stress-factor-verify.json").read_text())
    image = (run / "attempt-0.bin").read_bytes()
    image_sha = hashlib.sha256(image).hexdigest()
    if not (startup.get("xip_scan_trial") and startup.get("owned_work_trial") and
            not startup.get("oom_trial") and startup["heap_bytes"] == 200000 and
            stress["image_sha256"] == image_sha and
            stress["normal_quit_and_os_release"] and
            stress["guest_reset_count"] == 0):
        raise RuntimeError("requires the validated 200 KB FlowEVO XIP image")
    carriers = list(run.glob("attempt-0-pad-*.8mp2"))
    carriers = [path for path in carriers if path.read_bytes().count(image) == 1]
    if not carriers:
        raise RuntimeError("no unique Archive carrier for this image")
    carrier = sorted(carriers, key=lambda path: path.name)[0]
    image_offset = carrier.read_bytes().find(image)
    mpy = (run / "GIACTXT.mpy").read_bytes()
    mpy_offset = carrier.read_bytes().find(mpy)
    if mpy_offset < 0:
        raise RuntimeError("carrier does not contain the expected MPY header")
    out.mkdir(parents=True, exist_ok=True)
    module = out / "GIACTXT.8mp2"
    shutil.copyfile(carrier, module)
    template = (DEMO / "xip_transfer_probe.c.in").read_text(encoding="ascii")
    values = {"__IMAGE_BYTES__": str(len(image)),
              "__IMAGE_HASH__": f"0x{fnv32(image):08x}"}
    for i in range(4):
        values[f"__SIG{i}__"] = f"0x{int.from_bytes(image[4*i:4*i+4], 'little'):08x}"
    for key, value in values.items():
        template = template.replace(key, value)
    source = out / "xip_check.c"
    source.write_text(template, encoding="ascii")
    program = out / "XIPCHK.py"
    subprocess.run([sys.executable, str(ROOT / "tools/build.py"), str(source),
                    "--output", str(program)], cwd=ROOT, check=True,
                   stdout=subprocess.DEVNULL)
    payload = (out / "payload.bin").read_bytes()
    if len(payload) > 4096:
        raise RuntimeError(f"scanner exceeds hardware-tested 4 KiB limit: {len(payload)}")
    manifest = {
        "firmware_version": "7.1.0.4421",
        "physical_hardware_tested": False,
        "purpose": "read-only transfer/integrity probe; does not execute FlowEVO image",
        "module": module.name,
        "module_bytes": module.stat().st_size,
        "module_sha256": hashlib.sha256(module.read_bytes()).hexdigest(),
        "python_program": program.name,
        "python_sha256": hashlib.sha256(program.read_bytes()).hexdigest(),
        "scanner_native_bytes": len(payload),
        "image_bytes": len(image),
        "image_offset_in_module": image_offset,
        "mpy_offset_in_module": mpy_offset,
        "mpy_bytes": len(mpy),
        "image_sha256": image_sha,
        "image_fnv32": f"0x{fnv32(image):08x}",
        "expected_result": "NATIVE 42",
        "missing_image_result": "NATIVE 1",
        "ambiguous_image_result": "NATIVE 2",
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
