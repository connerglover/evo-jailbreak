"""Probe the development-certificate update route on disposable emulator flash.

The payloads are prefixes of the stock OS package, not valid certificates.
This only measures rejection behavior and must never be used on hardware.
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
from probe_update_package import HOME_SHA256, PACKAGE_TO_VMA, SMARTPAD_HEADER, run
from trace_boot_validation import read_registers, rehash_smartpad


SIZES = (2047, 2048, 2049, 2050, 2304)
URI = "hh01/upd/devcert?bundle=1&prodnum=23&version=7.1.0.4421"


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
    output = Path(tempfile.mkdtemp(prefix="certificate-route-", dir=output_root))
    with zipfile.ZipFile(bundle) as archive:
        stock = archive.read("TI84Evo_Package.84pk2")
    baseline = output / "baseline.flash"
    if run(output / "provision.txt", str(cli), "provision", str(bundle),
           "--flash-file", str(baseline)).returncode:
        raise RuntimeError("emulator provisioning failed")
    original = baseline.read_bytes()
    if original[:8] != b"EVOFLASH":
        raise RuntimeError("unexpected emulator flash format")

    route_flash = output / "route-break.flash"
    shutil.copyfile(baseline, route_flash)
    route_payload = output / "route-break.bin"
    route_payload.write_bytes(stock[:2048])
    route = run(output / "route-break.txt", str(sender), str(bundle),
                str(route_flash), str(route_payload), "UNUSED",
                str(output / "route-break.state"), "--package-file",
                env={**os.environ, "EVO_PACKAGE_URI": URI,
                     "EVO_PACKAGE_BREAK": "0014f800"})
    route_report = route.stdout + route.stderr
    if (route.returncode == 0 or "guest transfer stop pc=0x0014f800" not in route_report
            or "package rejected after 0 bytes" not in route_report):
        raise RuntimeError(f"devcert route breakpoint was not reached: {route_report[-800:]}")

    secure_flash = output / "secure-copy.flash"
    shutil.copyfile(baseline, secure_flash)
    secure_copy = run(output / "secure-copy.txt", str(sender), str(bundle),
                      str(secure_flash), str(route_payload), "UNUSED",
                      str(output / "secure-copy.state"), "--package-file",
                      env={**os.environ, "EVO_PACKAGE_URI": URI,
                           "EVO_PACKAGE_WATCH_READ": "20037e00:10"})
    secure_report = secure_copy.stdout + secure_copy.stderr
    if (secure_copy.returncode == 0 or
            "GuestStopped(Watchpoint { addr: 537099776, dir: Read" not in secure_report or
            "pc: 269256910" not in secure_report):
        raise RuntimeError(f"secure copy watchpoint was not reached: {secure_report[-800:]}")

    finalize_flash = output / "finalize-break.flash"
    shutil.copyfile(baseline, finalize_flash)
    finalize = run(output / "finalize-break.txt", str(sender), str(bundle),
                   str(finalize_flash), str(route_payload), "UNUSED",
                   str(output / "finalize-break.state"), "--package-file",
                   env={**os.environ, "EVO_PACKAGE_URI": URI,
                        "EVO_PACKAGE_BREAK": "100d9436"})
    finalize_report = finalize.stdout + finalize.stderr
    if (finalize.returncode == 0 or
            "guest transfer stop pc=0x100d9436" not in finalize_report or
            "package rejected after 2048 bytes" not in finalize_report):
        raise RuntimeError(f"certificate finalizer breakpoint was not reached: {finalize_report[-800:]}")

    synthetic = bytearray(b"\xff" * 2048)
    struct.pack_into("<I", synthetic, 0, 0x96F3B83D)
    struct.pack_into("<H", synthetic, 8, 0x20)
    struct.pack_into("<HII", synthetic, 10, 0, 0, 0)
    synthetic_file = output / "synthetic-header.bin"
    synthetic_file.write_bytes(synthetic)
    synthetic_flash = output / "synthetic-header.flash"
    shutil.copyfile(baseline, synthetic_flash)
    synthetic_break = run(output / "synthetic-break.txt", str(sender), str(bundle),
                          str(synthetic_flash), str(synthetic_file), "UNUSED",
                          str(output / "synthetic-break.state"), "--package-file",
                          env={**os.environ, "EVO_PACKAGE_URI": URI,
                               "EVO_PACKAGE_BREAK": "100d9436"})
    if (synthetic_break.returncode == 0 or
            "guest transfer stop pc=0x100d9436" not in
            synthetic_break.stdout + synthetic_break.stderr):
        raise RuntimeError("synthetic header did not reach secure finalizer")
    synthetic_trace = run(output / "synthetic-trace.txt", str(cli), "run", str(bundle),
                          "--flash-file", str(synthetic_flash), "--load-state",
                          str(output / "synthetic-break.state"), "--break", "100d943a",
                          "--max-cycles", "20000000", "--trace-range",
                          "100bb0b0..100cc800")
    trace = synthetic_trace.stdout + synthetic_trace.stderr
    if (synthetic_trace.returncode or
            "stop: breakpoint pc=0x100d943a" not in trace or
            "S 100cc70e: ldr r0, [r0, #12]" not in trace or
            "S 100bb122: bl 0x100bd290" not in trace or
            "S 100bb172: movs r0, #4" not in trace):
        raise RuntimeError("synthetic header did not pass shape checks and fail later validation")

    app_base = SMARTPAD_HEADER - PACKAGE_TO_VMA
    header_size, protected_size, image_size = struct.unpack_from("<HHI", stock, app_base + 8)
    regular = app_base + header_size + image_size + protected_size
    if ((header_size, protected_size, image_size,
         struct.unpack_from("<HH", stock, regular),
         struct.unpack_from("<HH", stock, regular + 40),
         struct.unpack_from("<HH", stock, regular + 76))
            != (0x40, 0x0C, 0x3F0, (0x6907, 0x1D0), (1, 32), (0x23, 384))):
        raise RuntimeError("unexpected stock SmartPad signature layout")
    signed_shape = bytearray(synthetic)
    struct.pack_into("<HH", signed_shape, 32, 0x6907, 464)
    struct.pack_into("<HH", signed_shape, 36, 0x10, 32)
    signed_shape[40:72] = hashlib.sha256(signed_shape[:32]).digest()
    struct.pack_into("<HH", signed_shape, 72, 1, 32)
    signed_shape[76:108] = stock[regular + 44:regular + 76]
    struct.pack_into("<HH", signed_shape, 108, 0x23, 384)
    signed_shape[112:496] = stock[regular + 80:regular + 464]
    signed_shape_file = output / "synthetic-signed-shape.bin"
    signed_shape_file.write_bytes(signed_shape)
    signed_shape_flash = output / "synthetic-signed-shape.flash"
    shutil.copyfile(baseline, signed_shape_flash)
    signed_shape_break = run(output / "synthetic-signed-shape-break.txt", str(sender),
                             str(bundle), str(signed_shape_flash), str(signed_shape_file),
                             "UNUSED", str(output / "synthetic-signed-shape.state"),
                             "--package-file", env={**os.environ, "EVO_PACKAGE_URI": URI,
                                                   "EVO_PACKAGE_BREAK": "100d9436"})
    if (signed_shape_break.returncode == 0 or
            "guest transfer stop pc=0x100d9436" not in
            signed_shape_break.stdout + signed_shape_break.stderr):
        raise RuntimeError("signed-shape candidate did not reach secure finalizer")
    signed_shape_trace = run(output / "synthetic-signed-shape-trace.txt", str(cli), "run",
                             str(bundle), "--flash-file", str(signed_shape_flash),
                             "--load-state", str(output / "synthetic-signed-shape.state"),
                             "--break", "100d943a", "--max-cycles", "20000000",
                             "--trace-range", "100bda30..100be040")
    signed_trace = signed_shape_trace.stdout + signed_shape_trace.stderr
    if (signed_shape_trace.returncode or
            "stop: breakpoint pc=0x100d943a" not in signed_trace or
            "S 100bdcc4: beq 0x100bdc74" not in signed_trace or
            "S 100bdbc4: bl 0x100be010" not in signed_trace):
        raise RuntimeError("signed-shape candidate did not reach digest and signature checks")
    rejected_flash = output / "synthetic-signed-shape-rejected.flash"
    shutil.copyfile(baseline, rejected_flash)
    rejected = run(output / "synthetic-signed-shape-rejected.txt", str(sender),
                   str(bundle), str(rejected_flash), str(signed_shape_file), "UNUSED",
                   str(output / "synthetic-signed-shape-rejected.state"),
                   "--package-file", env={**os.environ, "EVO_PACKAGE_URI": URI})
    rejected_report = rejected.stdout + rejected.stderr
    if (rejected.returncode == 0 or 'Remote("IN")' not in rejected_report or
            "package rejected after 2048 bytes" not in rejected_report):
        raise RuntimeError("signed-shape candidate was not rejected as expected")
    rejected_bytes = rejected_flash.read_bytes()
    for address in (0x380000, SMARTPAD_HEADER):
        start = 16 + address
        if rejected_bytes[start:start + 16] != original[start:start + 16]:
            raise RuntimeError("signed-shape trial changed an OS or App header")
    cert_slot = 16 + 0x80800
    if (original[cert_slot:cert_slot + 2048] != b"\xff" * 2048 or
            rejected_bytes[cert_slot:cert_slot + 2048] != signed_shape):
        raise RuntimeError("rejected candidate did not remain in the devcert flash slot")
    cold_flash = output / "synthetic-signed-shape-cold.flash"
    shutil.copyfile(rejected_flash, cold_flash)
    cold_screen = output / "synthetic-signed-shape-cold.png"
    cold = run(output / "synthetic-signed-shape-cold.txt", str(cli), "run", str(bundle),
               "--flash-file", str(cold_flash), "--max-cycles", "700000000",
               "--screenshot", str(cold_screen))
    if (cold.returncode or "resets: 0" not in cold.stdout + cold.stderr or
            hashlib.sha256(cold_screen.read_bytes()).hexdigest() != HOME_SHA256):
        raise RuntimeError("rejected certificate slot did not cold-boot to stock Home")
    modified_app_flash = output / "rejected-cert-modified-app.flash"
    modified_app = bytearray(rejected_bytes)
    rehash_smartpad(modified_app)
    modified_app_flash.write_bytes(modified_app)
    validation_state = output / "rejected-cert-modified-app.state"
    validation = run(output / "rejected-cert-modified-app.txt", str(cli), "run",
                     str(bundle), "--flash-file", str(modified_app_flash),
                     "--break", "00105e4a", "--max-cycles", "700000000",
                     "--save-state", str(validation_state))
    if (validation.returncode or
            "stop: breakpoint pc=0x00105e4a" not in validation.stdout + validation.stderr or
            read_registers(cli, bundle, modified_app_flash, validation_state, (0,))[0] != 4 or
            modified_app_flash.read_bytes()[cert_slot:cert_slot + 2048] != signed_shape):
        raise RuntimeError("rejected certificate unexpectedly changed App validation")

    results = {}
    for size in SIZES:
        name = f"stock-prefix-{size}"
        flash = output / f"{name}.flash"
        shutil.copyfile(baseline, flash)
        payload = output / f"{name}.bin"
        payload.write_bytes(stock[:size])
        response = run(output / f"{name}-send.txt", str(sender), str(bundle),
                       str(flash), str(payload), "UNUSED", str(output / f"{name}.state"),
                       "--package-file", env={**os.environ, "EVO_PACKAGE_URI": URI})
        report = response.stdout + response.stderr
        expected = "IN" if size <= 2048 else "FL"
        if (response.returncode == 0 or f'Remote("{expected}")' not in report
                or f"package rejected after {size} bytes" not in report):
            raise RuntimeError(f"unexpected {name} response: {report[-800:]}")
        current = flash.read_bytes()
        if len(current) != len(original):
            raise RuntimeError(f"{name} flash size changed")
        for label, address in (("OS", 0x380000), ("SmartPad", SMARTPAD_HEADER)):
            start = 16 + address
            if current[start:start + 16] != original[start:start + 16]:
                raise RuntimeError(f"{name} changed {label} header")
        results[name] = {"response": expected, "rejected_after_bytes": size,
                         "headers_intact": True}

    summary = {"bundle_sha256": hashlib.sha256(bundle.read_bytes()).hexdigest(),
               "uri": URI, "route_breakpoint_reached": "0x0014f800",
               "payload_read_in_secure_memcpy": True,
               "secure_finalizer_breakpoint_reached": "0x100d9436",
               "synthetic_header_passed_shape_checks": True,
               "synthetic_header_rejected_by_later_validation": True,
               "synthetic_signed_shape_reached_signature_verifier": True,
               "synthetic_signed_shape_rejected": True,
               "rejected_certificate_bytes_persisted": True,
               "cold_boot_after_rejection_home": True,
               "rejected_certificate_does_not_authorize_modified_app": True,
               "results": results, "evidence_dir": str(output),
               "scope": "emulator only; invalid stock-package prefixes and synthetic images; no certificate accepted"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
