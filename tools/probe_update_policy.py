"""Test update policy 1, 2, and 3 on disposable emulator flash only.

The modified package under policy 1 erases the OS and App slots before its
signature rejection. Never send that package to hardware.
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
from probe_update_package import (HOME_SHA256, INSTALL_SHA256, SMARTPAD_HEADER,
                                  patch_smartpad, run)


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
    output = Path(tempfile.mkdtemp(prefix="update-policy-", dir=output_root))
    with zipfile.ZipFile(bundle) as archive:
        stock = archive.read("TI84Evo_Package.84pk2")
    modified, digest = patch_smartpad(stock)
    (output / "stock.84pk2").write_bytes(stock)
    (output / "modified.84pk2").write_bytes(modified)
    baseline = output / "baseline.flash"
    if run(output / "provision.txt", str(cli), "provision", str(bundle),
           "--flash-file", str(baseline)).returncode:
        raise RuntimeError("emulator provisioning failed")
    original = baseline.read_bytes()
    if original[:8] != b"EVOFLASH":
        raise RuntimeError("unexpected flash format")

    cases = {
        "modified_policy_1": (modified, 1, "IN", True),
        "modified_policy_2": (modified, 2, "NR", False),
        "stock_policy_2": (stock, 2, "NR", False),
        "modified_policy_3": (modified, 3, "PM", False),
    }
    results = {}
    for name, (payload, policy, expected, erased) in cases.items():
        flash = output / f"{name}.flash"
        shutil.copyfile(baseline, flash)
        source = output / f"{name}.84pk2"
        source.write_bytes(payload)
        uri = ("hh01/upd/pkg?bundle=1&prodnum=23&version=7.1.0.4421"
               f"&policy={policy}")
        response = run(output / f"{name}-send.txt", str(sender), str(bundle),
                       str(flash), str(source), "UNUSED", str(output / f"{name}.state"),
                       "--package-file", env={**os.environ, "EVO_PACKAGE_URI": uri})
        report = response.stdout + response.stderr
        if response.returncode == 0 or f'Remote("{expected}")' not in report:
            raise RuntimeError(f"unexpected {name} response: {report[-500:]}")
        count = len(payload) if expected == "IN" else 900
        if f"package rejected after {count} bytes" not in report:
            raise RuntimeError(f"unexpected {name} rejection stage: {report[-500:]}")
        current = flash.read_bytes()
        if len(current) != len(original):
            raise RuntimeError(f"{name} flash size changed")
        for label, address in (("OS", 0x380000), ("SmartPad", SMARTPAD_HEADER)):
            expected_header = (b"\xff" * 16 if erased else
                               original[16 + address:16 + address + 16])
            if current[16 + address:16 + address + 16] != expected_header:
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
        results[name] = {"response": expected, "rejected_after_bytes": count,
                         "os_and_smartpad_headers_erased": erased,
                         "cold_screen": "Install OS & Apps" if erased else "Home"}

    summary = {"bundle_sha256": hashlib.sha256(bundle.read_bytes()).hexdigest(),
               "modified_smartpad_digest": digest, "results": results,
               "evidence_dir": str(output),
               "scope": "update policy on disposable emulator flash; no hardware transfer or signature bypass"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
