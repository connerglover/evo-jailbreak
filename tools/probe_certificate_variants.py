"""Compare four certificate update resources with one invalid signed-shape image.

Uses only disposable emulator flash. The candidate borrows a stock App
signature for a different image and is not an authorized certificate.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from probe_update_package import HOME_SHA256, SMARTPAD_HEADER, run
from trace_boot_validation import read_registers, rehash_smartpad


ROUTES = ("devcert", "dbgcert", "revcert", "testcert")
SLOTS = {"devcert": 0x80800, "dbgcert": 0x80000,
         "revcert": 0x81000, "testcert": 0x82000}
URI = "hh01/upd/{}?bundle=1&prodnum=23&version=7.1.0.4421"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("certificate_evidence_dir", type=Path,
                        help="completed probe_certificate_route.py evidence")
    parser.add_argument("--bundle", type=Path, default=ROOT /
                        "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--target", type=Path, default=ROOT.parent /
                        "ti84evo-emu/target/release")
    args = parser.parse_args()
    source, bundle, target = (args.certificate_evidence_dir.resolve(),
                              args.bundle.resolve(), args.target.resolve())
    audit(bundle)
    prior = json.loads((source / "summary.json").read_text(encoding="utf-8"))
    if not prior.get("synthetic_signed_shape_rejected"):
        parser.error("source evidence has no rejected synthetic signed-shape image")
    payload = (source / "synthetic-signed-shape.bin").read_bytes()
    if (len(payload) != 2048 or
            int.from_bytes(payload[:4], "little") != 0x96F3B83D or
            int.from_bytes(payload[8:10], "little") != 32):
        parser.error("unexpected candidate image")
    baseline = (source / "baseline.flash").read_bytes()
    if baseline[:8] != b"EVOFLASH":
        parser.error("unexpected source flash format")
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    if not cli.is_file() or not sender.is_file():
        parser.error("emulator CLI or sender missing")
    output_root = ROOT / ".build"
    output_root.mkdir(exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix="certificate-variants-", dir=output_root))
    candidate = output / "candidate.bin"
    candidate.write_bytes(payload)
    results = {}
    for route in ROUTES:
        flash = output / f"{route}.flash"
        flash.write_bytes(baseline)
        response = run(output / f"{route}-send.txt", str(sender), str(bundle),
                       str(flash), str(candidate), "UNUSED",
                       str(output / f"{route}.state"), "--package-file",
                       env={**os.environ, "EVO_PACKAGE_URI": URI.format(route)})
        report = response.stdout + response.stderr
        current = flash.read_bytes()
        if len(current) != len(baseline):
            raise RuntimeError(f"{route} changed emulator flash length")
        headers_intact = all(
            current[16 + address:16 + address + 16] ==
            baseline[16 + address:16 + address + 16]
            for address in (0x380000, SMARTPAD_HEADER))
        secure_changes = [address for address in range(0x380000)
                          if current[16 + address] != baseline[16 + address]]
        locations = []
        offset = current.find(payload, 16, 16 + 0x380000)
        while offset >= 0:
            locations.append(f"0x{offset - 16:06x}")
            offset = current.find(payload, offset + 1, 16 + 0x380000)
        screen = output / f"{route}-cold.png"
        cold = run(output / f"{route}-cold.txt", str(cli), "run", str(bundle),
                   "--flash-file", str(flash), "--max-cycles", "700000000",
                   "--screenshot", str(screen))
        modified_flash = output / f"{route}-modified-app.flash"
        modified = bytearray(current)
        rehash_smartpad(modified)
        modified_flash.write_bytes(modified)
        validation_state = output / f"{route}-validation.state"
        validation = run(output / f"{route}-validation.txt", str(cli), "run",
                         str(bundle), "--flash-file", str(modified_flash),
                         "--break", "00105e4a", "--max-cycles", "700000000",
                         "--save-state", str(validation_state))
        if "stop: breakpoint pc=0x00105e4a" not in validation.stdout + validation.stderr:
            raise RuntimeError(f"{route} modified App did not reach secure result")
        secure_result = read_registers(cli, bundle, modified_flash,
                                       validation_state, (0,))[0]
        candidate_preserved = (modified_flash.read_bytes()[
            16 + SLOTS[route]:16 + SLOTS[route] + len(payload)] == payload)
        cold_home = (screen.is_file() and
                     hashlib.sha256(screen.read_bytes()).hexdigest() ==
                     HOME_SHA256)
        if (response.returncode == 0 or 'Remote("IN")' not in report or
                not headers_intact or locations != [f"0x{SLOTS[route]:06x}"] or
                "resets: 0 " not in cold.stdout + cold.stderr or
                not cold_home or secure_result != 4 or not candidate_preserved):
            raise RuntimeError(f"{route} certificate route behavior changed")
        results[route] = {
            "send_exit_code": response.returncode,
            "send_tail": report.strip().splitlines()[-1] if report.strip() else "",
            "os_and_smartpad_headers_intact": headers_intact,
            "secure_flash_changed_bytes": len(secure_changes),
            "secure_flash_first_change": (f"0x{secure_changes[0]:06x}"
                                          if secure_changes else None),
            "candidate_locations": locations,
            "cold_boot_resets_zero": "resets: 0 " in cold.stdout + cold.stderr,
            "cold_boot_home": cold_home,
            "rehashed_smartpad_secure_status": secure_result,
            "candidate_still_in_secure_slot_after_validation": candidate_preserved,
        }
    summary = {"candidate_sha256": hashlib.sha256(payload).hexdigest(),
               "routes": results, "evidence_dir": str(output),
               "scope": "invalid certificate candidate on disposable emulator flash only"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
