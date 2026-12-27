"""Test a stock signed App image at the devcert update resource.

The App is unmodified but is not a development certificate. Use only
disposable emulator flash: the rejected payload is written into a secure slot.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import zipfile

from audit_launcher_registry import ROOT, audit
from probe_single_app_update import extract_signed_smartpad
from probe_update_package import HOME_SHA256, SMARTPAD_HEADER, run


URI = "hh01/upd/devcert?bundle=1&prodnum=23&version=7.1.0.4421"
SLOT = 0x80800


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, default=ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--target", type=Path, default=ROOT.parent / "ti84evo-emu/target/release")
    args = parser.parse_args()
    bundle, target = args.bundle.resolve(), args.target.resolve()
    audit(bundle)
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    for binary in (cli, sender):
        if not binary.is_file():
            parser.error(f"missing emulator tool: {binary}")

    output_root = ROOT / ".build"
    output_root.mkdir(exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix="signed-app-certificate-", dir=output_root))
    with zipfile.ZipFile(bundle) as archive:
        image = extract_signed_smartpad(archive.read("TI84Evo_Package.84pk2"))
    image_file = output / "stock-signed-smartpad.bin"
    image_file.write_bytes(image)
    baseline = output / "baseline.flash"
    provision = run(output / "provision.txt", str(cli), "provision", str(bundle),
                    "--flash-file", str(baseline))
    if provision.returncode:
        raise RuntimeError(f"emulator provisioning failed: {provision.stderr[-400:]}")
    original = baseline.read_bytes()
    if original[:8] != b"EVOFLASH" or original[16 + SLOT:16 + SLOT + 0x800] != b"\xff" * 0x800:
        raise RuntimeError("unexpected baseline flash or development certificate slot")
    if original[16 + 0xcc70a:16 + 0xcc70e] != bytes.fromhex("20290fd1"):
        raise RuntimeError("secure certificate header-size comparison changed")

    rejected_flash = output / "rejected.flash"
    shutil.copyfile(baseline, rejected_flash)
    rejected = run(output / "rejected.txt", str(sender), str(bundle),
                   str(rejected_flash), str(image_file), "UNUSED",
                   str(output / "rejected.state"), "--package-file",
                   env={**os.environ, "EVO_PACKAGE_URI": URI})
    report = rejected.stdout + rejected.stderr
    if (rejected.returncode == 0 or 'Remote("IN")' not in report or
            f"package rejected after {len(image)} bytes" not in report):
        raise RuntimeError(f"signed App certificate result changed: {report[-500:]}")
    current = rejected_flash.read_bytes()
    if (current[16 + SLOT:16 + SLOT + len(image)] != image or
            current[16 + SLOT + len(image):16 + SLOT + 0x800] !=
            b"\xff" * (0x800 - len(image))):
        raise RuntimeError("rejected image was not retained in the devcert slot")
    for address in (0x380000, SMARTPAD_HEADER):
        offset = 16 + address
        if current[offset:offset + 16] != original[offset:offset + 16]:
            raise RuntimeError("certificate trial changed an OS or SmartPad image header")
    cold_flash = output / "cold.flash"
    shutil.copyfile(rejected_flash, cold_flash)
    screenshot = output / "cold.png"
    cold = run(output / "cold.txt", str(cli), "run", str(bundle),
               "--flash-file", str(cold_flash), "--max-cycles", "700000000",
               "--screenshot", str(screenshot))
    if (cold.returncode or "resets: 0" not in cold.stdout or
            "stop: cycle-limit" not in cold.stdout or
            hashlib.sha256(screenshot.read_bytes()).hexdigest() != HOME_SHA256):
        raise RuntimeError("rejected certificate image changed the cold boot")

    parser_flash = output / "header-break.flash"
    shutil.copyfile(baseline, parser_flash)
    header = run(output / "header-break.txt", str(sender), str(bundle),
                 str(parser_flash), str(image_file), "UNUSED",
                 str(output / "header-break.state"), "--package-file",
                 env={**os.environ, "EVO_PACKAGE_URI": URI,
                      "EVO_PACKAGE_BREAK": "100cc70c"})
    header_report = header.stdout + header.stderr
    if (header.returncode == 0 or
            "guest transfer stop pc=0x100cc70c" not in header_report or
            "r1=0x00000040" not in header_report):
        raise RuntimeError(f"certificate header parser result changed: {header_report[-500:]}")

    summary = {"bundle_sha256": hashlib.sha256(bundle.read_bytes()).hexdigest(),
               "source_image": "unmodified signed stock SmartPad",
               "image_bytes": len(image), "image_header_bytes": 0x40,
               "required_certificate_header_bytes": 0x20,
               "devcert_response": "IN", "devcert_slot_retained_image": True,
               "cold_boot": "stock Home, zero resets",
               "secure_header_breakpoint": "0x100cc70c",
               "evidence_dir": str(output),
               "scope": "disposable emulator flash only; no certificate acceptance or App authorization"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
