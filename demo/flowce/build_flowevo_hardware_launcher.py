"""Package the exact aligned full-image scanner as a hardware launch trial."""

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
    parser.add_argument("run_dir", type=pathlib.Path)
    parser.add_argument("--output", type=pathlib.Path,
                        default=ROOT / "deliver/FLOWRUN")
    args = parser.parse_args()
    run = args.run_dir.resolve()
    out = args.output.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    transfer = json.loads((TRANSFER / "manifest.json").read_text())
    module = (TRANSFER / transfer["module"]).read_bytes()
    image = module[transfer["image_offset_in_module"]:
                   transfer["image_offset_in_module"] + transfer["image_bytes"]]
    if (hashlib.sha256(module).hexdigest() != transfer["module_sha256"] or
            hashlib.sha256(image).hexdigest() != transfer["image_sha256"] or
            hashlib.sha256((run / "attempt-0.bin").read_bytes()).hexdigest() !=
            transfer["image_sha256"] or
            not startup.get("xip_scan_trial") or
            not startup.get("owned_work_trial") or
            not startup.get("direct_poll") or
            startup.get("oom_trial") or startup["heap_bytes"] != 200000):
        raise RuntimeError("the physically aligned image is not this validated run")
    source = (DEMO / "xip_scan_hook_template.c").read_text(encoding="ascii")
    values = {"__IMAGE_BYTES__": str(len(image)),
              "__IMAGE_HASH__": f"0x{fnv32(image):08x}"}
    for index in range(4):
        values[f"__SIG{index}__"] = (
            f"0x{int.from_bytes(image[4*index:4*index+4], 'little'):08x}")
    for key, value in values.items():
        source = source.replace(key, value)
    out.mkdir(parents=True, exist_ok=True)
    native_source = out / "flowrun.c"
    native_source.write_text(source, encoding="ascii")
    program = out / "FLOWRUN.py"
    subprocess.run([sys.executable, str(ROOT / "tools/build.py"),
                    str(native_source), "--output", str(program)],
                   cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    payload = (out / "payload.bin").read_bytes()
    (out / "payload.o").unlink(missing_ok=True)
    if len(payload) > 4096:
        raise RuntimeError("full-image scanner exceeds physical 4 KiB limit")
    # The earlier guest run installed and launched this same scanner. A
    # byte-for-byte comparison ties the deliverable to that observed trace.
    if (payload != (run / "payload.bin").read_bytes() or
            program.read_bytes() != (run / "XIPSCAN.py").read_bytes()):
        raise RuntimeError("hardware launcher differs from validated scanner")
    manifest = {"firmware_version": "7.1.0.4421",
                "diagnostic_only": True,
                "physical_hardware_tested": True,
                "physical_result": "splash shown; first key caused RAM Cleared on OS 7.1.0.4421",
                "requires_aligned_image": True,
                "carrier": "deliver/FLOWXFER/GIACTXT.8mp2",
                "carrier_sha256": transfer["module_sha256"],
                "image_bytes": len(image),
                "image_sha256": transfer["image_sha256"],
                "image_fnv32": transfer["image_fnv32"],
                "installer": program.name,
                "installer_sha256": hashlib.sha256(program.read_bytes()).hexdigest(),
                "scanner_bytes": len(payload),
                "scanner_sha256": hashlib.sha256(payload).hexdigest(),
                "expected_install": "NATIVE 42",
                "conditional_cleanup": "NATIVE 97 only when callback marker is 79",
                "source_run_image_sha256": hashlib.sha256(
                    (run / "attempt-0.bin").read_bytes()).hexdigest()}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
