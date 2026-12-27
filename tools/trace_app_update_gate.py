"""Trace stock signed App update URIs before the update service starts.

All transfers use disposable emulator flash. A breakpoint prevents image writes
for URI forms that reach the parser's final decision; this is not a hardware test.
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
from probe_single_app_update import VERSION, extract_signed_smartpad
from probe_update_package import SMARTPAD_HEADER, run
from trace_boot_validation import read_registers


BREAKPOINT = "0014f9f2"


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
    output = Path(tempfile.mkdtemp(prefix="app-update-gate-", dir=output_root))
    with zipfile.ZipFile(bundle) as archive:
        image = extract_signed_smartpad(archive.read("TI84Evo_Package.84pk2"))
    source = output / "stock-smartpad.84pk2"
    source.write_bytes(image)
    baseline = output / "baseline.flash"
    provision = run(output / "provision.txt", str(cli), "provision", str(bundle),
                    "--flash-file", str(baseline))
    if provision.returncode:
        raise RuntimeError(f"emulator provisioning failed: {provision.stderr[-400:]}")
    original = baseline.read_bytes()
    if original[:8] != b"EVOFLASH":
        raise RuntimeError("unexpected flash file")

    uris = {
        "package_bundle_0": f"hh01/upd/pkg?bundle=0&prodnum=23&version={VERSION}",
        "package_bundle_1_control": f"hh01/upd/pkg?bundle=1&prodnum=23&version={VERSION}",
        "app_resource": f"hh01/upd/app?prodnum=23&version={VERSION}",
    }
    results = {}
    for name, uri in uris.items():
        flash = output / f"{name}.flash"
        state = output / f"{name}.state"
        shutil.copyfile(baseline, flash)
        response = run(output / f"{name}.txt", str(sender), str(bundle),
                       str(flash), str(source), "UNUSED", str(state),
                       "--package-file", env={**os.environ, "EVO_PACKAGE_URI": uri,
                                              "EVO_PACKAGE_BREAK": BREAKPOINT})
        report = response.stdout + response.stderr
        stopped = f"guest transfer stop pc=0x{BREAKPOINT}" in report
        if response.returncode == 0:
            raise RuntimeError(f"{name} unexpectedly completed the update")
        if not stopped and 'Remote("PM")' not in report:
            raise RuntimeError(f"{name} unexpected stop: {report[-500:]}")
        current = flash.read_bytes()
        for address in (0x380000, SMARTPAD_HEADER):
            offset = 16 + address
            if current[offset:offset + 16] != original[offset:offset + 16]:
                raise RuntimeError(f"{name} changed a firmware image header")
        result = {"uri": uri, "parser_decision_reached": stopped,
                  "response": "breakpoint" if stopped else "PM"}
        if stopped:
            values = read_registers(cli, bundle, flash, state,
                                    (0, 1, 2, 4, 5, 6, 7, 8, 15))
            if values[15] != int(BREAKPOINT, 16):
                raise RuntimeError(f"{name} saved state is not at parser decision")
            result["registers_at_decision"] = {f"r{number}": f"0x{value:08x}"
                                               for number, value in values.items()}
        results[name] = result

    summary = {"bundle_sha256": hashlib.sha256(bundle.read_bytes()).hexdigest(),
               "signed_app_bytes": len(image), "results": results,
               "evidence_dir": str(output),
               "scope": "URI parser on disposable emulator flash; no hardware or unsigned App transfer"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
