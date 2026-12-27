"""Probe App-only update URIs with a stock signed image on disposable emulator flash.

The bundle=1 single-image trial can erase firmware slots before rejecting the
package. Never send it to hardware.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import tempfile
import zipfile

from audit_launcher_registry import ROOT, audit
from probe_update_package import (HOME_SHA256, INSTALL_SHA256, PACKAGE_TO_VMA,
                                  SMARTPAD_HEADER, run)


VERSION = "7.1.0.4421"


def extract_signed_smartpad(package: bytes) -> bytes:
    """Return the exact stock signed SmartPad image, checking its layout."""
    base = SMARTPAD_HEADER - PACKAGE_TO_VMA
    header_size, protected_size, image_size = struct.unpack_from("<HHI", package, base + 8)
    regular = base + header_size + image_size + protected_size
    magic, regular_size = struct.unpack_from("<HH", package, regular)
    if ((header_size, protected_size, image_size, magic, regular_size)
            != (0x40, 0x0C, 0x3F0, 0x6907, 0x1D0)):
        raise RuntimeError("unexpected stock SmartPad image layout")
    digest_kind, digest_size = struct.unpack_from("<HH", package, regular + 4)
    keyhash_kind, keyhash_size = struct.unpack_from("<HH", package, regular + 40)
    signature_kind, signature_size = struct.unpack_from("<HH", package, regular + 76)
    if ((digest_kind, digest_size, signature_kind, signature_size)
            != (0x10, 32, 0x23, 384)
            or (keyhash_kind, keyhash_size) != (1, 32)
            or hashlib.sha256(package[base:regular]).digest()
            != package[regular + 8:regular + 40]):
        raise RuntimeError("stock SmartPad digest or signature TLV changed")
    image = package[base:regular + regular_size]
    if len(image) != 1548 or image[:4] != bytes.fromhex("3db8f396"):
        raise RuntimeError("unexpected stock SmartPad image length or magic")
    return image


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
    output = Path(tempfile.mkdtemp(prefix="single-app-update-", dir=output_root))
    with zipfile.ZipFile(bundle) as archive:
        package = archive.read("TI84Evo_Package.84pk2")
    image = extract_signed_smartpad(package)
    (output / "stock-smartpad.84pk2").write_bytes(image)
    (output / "stock-full.84pk2").write_bytes(package)

    baseline = output / "baseline.flash"
    if run(output / "provision.txt", str(cli), "provision", str(bundle),
           "--flash-file", str(baseline)).returncode:
        raise RuntimeError("emulator provisioning failed")
    original = baseline.read_bytes()
    if original[:8] != b"EVOFLASH":
        raise RuntimeError("unexpected flash file")

    cases = {
        "full_bundle_control": (f"hh01/upd/pkg?bundle=1&prodnum=23&version={VERSION}",
                                "stock-full.84pk2", "accepted", False),
        "single_app_bundle_0": (f"hh01/upd/pkg?bundle=0&prodnum=23&version={VERSION}",
                                "stock-smartpad.84pk2", "PM", False),
        "single_app_bundle_1": (f"hh01/upd/pkg?bundle=1&prodnum=23&version={VERSION}",
                                "stock-smartpad.84pk2", "IN", True),
        "single_app_uri": (f"hh01/upd/app?prodnum=23&version={VERSION}",
                           "stock-smartpad.84pk2", "PM", False),
    }
    results = {}
    for name, (uri, filename, expected, erased) in cases.items():
        flash = output / f"{name}.flash"
        shutil.copyfile(baseline, flash)
        response = run(output / f"{name}-send.txt", str(sender), str(bundle),
                       str(flash), str(output / filename), "UNUSED",
                       str(output / f"{name}.state"), "--package-file",
                       env={**os.environ, "EVO_PACKAGE_URI": uri})
        report = response.stdout + response.stderr
        if expected == "accepted":
            if response.returncode or "sent package through guest USB update resource" not in report:
                raise RuntimeError(f"{name} transfer was not accepted: {report[-500:]}")
        elif response.returncode == 0 or f'Remote("{expected}")' not in report:
            raise RuntimeError(f"{name} unexpected rejection: {report[-500:]}")
        current = flash.read_bytes()
        if len(current) != len(original):
            raise RuntimeError(f"{name} flash size changed")
        os_header = current[16 + 0x380000:16 + 0x380010]
        app_header = current[16 + SMARTPAD_HEADER:16 + SMARTPAD_HEADER + 16]
        for label, address, header in (("OS", 0x380000, os_header),
                                       ("SmartPad", SMARTPAD_HEADER, app_header)):
            expected_header = (b"\xff" * 16 if erased else
                               original[16 + address:16 + address + 16])
            if header != expected_header:
                raise RuntimeError(f"{name} changed {label} header unexpectedly")
        screenshot = output / f"{name}-cold.png"
        cold = run(output / f"{name}-cold.txt", str(cli), "run", str(bundle),
                   "--flash-file", str(flash), "--max-cycles", "700000000",
                   "--screenshot", str(screenshot))
        expected_screen = INSTALL_SHA256 if erased else HOME_SHA256
        if (cold.returncode or "stop: cycle-limit" not in cold.stdout
                or "resets: 0" not in cold.stdout
                or hashlib.sha256(screenshot.read_bytes()).hexdigest() != expected_screen):
            raise RuntimeError(f"{name} cold boot changed: {cold.stdout[-400:]}")
        results[name] = {"uri": uri, "response": expected,
                         "os_and_smartpad_headers_erased": erased,
                         "cold_screen": "Install OS & Apps" if erased else "Home"}

    summary = {"bundle_sha256": hashlib.sha256(bundle.read_bytes()).hexdigest(),
               "stock_signed_app_bytes": len(image), "results": results,
               "evidence_dir": str(output),
               "scope": "signed stock image on disposable emulator flash; no unsigned App or hardware transfer"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
