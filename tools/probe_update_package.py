"""Compare stock and rehashed-SmartPad bundle transfers on disposable guest flash."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import zipfile

from audit_launcher_registry import ROOT, audit


PACKAGE_TO_VMA = 0x280000
SMARTPAD_HEADER = 0x00674350
SMARTPAD_PROBE = 0x00674700
HOME_SHA256 = "a9e46fe62a7024878c4efe26ccd08f247e0ab0c06e2983e6d41504fce91b8e44"
INSTALL_SHA256 = "62572295cdf0660996878874298ba98913c47c6ca2254d76ccf3eb13e160d37f"


def run(path: Path, *command: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                            timeout=180, env=env)
    path.write_text(result.stdout + result.stderr, encoding="utf-8")
    return result


def patch_smartpad(package: bytes) -> tuple[bytes, str]:
    raw = bytearray(package)
    base = SMARTPAD_HEADER - PACKAGE_TO_VMA
    header_size, protected_size, image_size = struct.unpack_from("<HHI", raw, base + 8)
    regular = base + header_size + image_size + protected_size
    magic, total_size = struct.unpack_from("<HH", raw, regular)
    digest_type, digest_size = struct.unpack_from("<HH", raw, regular + 4)
    if ((header_size, protected_size, image_size, magic, total_size,
         digest_type, digest_size) != (0x40, 0x0c, 0x3f0, 0x6907, 0x1d0, 0x10, 32)):
        raise RuntimeError("unexpected SmartPad image or TLV layout")
    digest_at = regular + 8
    if hashlib.sha256(raw[base:regular]).digest() != raw[digest_at:digest_at + 32]:
        raise RuntimeError("stock SmartPad SHA-256 TLV does not match")
    raw[SMARTPAD_PROBE - PACKAGE_TO_VMA] ^= 1
    digest = hashlib.sha256(raw[base:regular]).digest()
    raw[digest_at:digest_at + 32] = digest
    return bytes(raw), digest.hex()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, default=ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--target", type=Path, default=ROOT.parent / "ti84evo-emu/target/release")
    parser.add_argument("--trace-secure", action="store_true", help="also stop during secure validation (two more full USB transfers)")
    args = parser.parse_args()
    bundle, target = args.bundle.resolve(), args.target.resolve()
    audit(bundle)
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    for binary in (cli, sender):
        if not binary.is_file():
            parser.error(f"build the emulator CLI and this crate first: {binary}")

    output_root = ROOT / ".build"
    output_root.mkdir(exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix="update-package-", dir=output_root))
    with zipfile.ZipFile(bundle) as archive:
        package = archive.read("TI84Evo_Package.84pk2")
    modified, digest = patch_smartpad(package)
    (output / "stock.84pk2").write_bytes(package)
    (output / "modified.84pk2").write_bytes(modified)
    baseline = output / "baseline.flash"
    if run(output / "provision.txt", str(cli), "provision", str(bundle),
           "--flash-file", str(baseline)).returncode:
        raise RuntimeError("emulator provisioning failed")
    baseline_bytes = baseline.read_bytes()
    if baseline_bytes[:8] != b"EVOFLASH":
        raise RuntimeError("unexpected emulator flash format")

    results = {}
    for name in ("stock", "modified"):
        flash = output / f"{name}.flash"
        shutil.copyfile(baseline, flash)
        response = run(output / f"{name}-send.txt", str(sender), str(bundle),
                       str(flash), str(output / f"{name}.84pk2"), "UNUSED",
                       str(output / f"{name}.state"), "--package-file")
        report = response.stdout + response.stderr
        if name == "stock":
            if response.returncode or "sent package through guest USB update resource" not in report:
                raise RuntimeError(f"stock update transfer failed: {report[-500:]}")
        elif (response.returncode == 0 or 'Remote("IN")' not in report
              or f"package rejected after {len(package)} bytes; TX B" not in report):
            raise RuntimeError(f"modified update transfer changed result: {report[-500:]}")
        current = flash.read_bytes()
        if len(current) != len(baseline_bytes):
            raise RuntimeError("emulator flash length changed")
        os_header = current[16 + 0x380000:16 + 0x380010]
        app_header = current[16 + SMARTPAD_HEADER:16 + SMARTPAD_HEADER + 16]
        if name == "stock":
            if os_header != baseline_bytes[16 + 0x380000:16 + 0x380010] or app_header != baseline_bytes[16 + SMARTPAD_HEADER:16 + SMARTPAD_HEADER + 16]:
                raise RuntimeError("stock transfer changed OS or SmartPad header")
        elif os_header != b"\xff" * 16 or app_header != b"\xff" * 16:
            raise RuntimeError("modified transfer no longer erases OS and SmartPad headers")
        screenshot = output / f"{name}-cold.png"
        cold = run(output / f"{name}-cold.txt", str(cli), "run", str(bundle),
                   "--flash-file", str(flash), "--max-cycles", "700000000",
                   "--screenshot", str(screenshot))
        screen_digest = hashlib.sha256(screenshot.read_bytes()).hexdigest()
        expected = HOME_SHA256 if name == "stock" else INSTALL_SHA256
        if (cold.returncode or "stop: cycle-limit" not in cold.stdout
                or "resets: 0" not in cold.stdout or screen_digest != expected):
            raise RuntimeError(f"{name} cold boot changed: {cold.stdout[-400:]} {screen_digest}")
        results[name] = {"transfer": "accepted" if name == "stock" else "IN rejected",
                         "os_header_erased": os_header == b"\xff" * 16,
                         "smartpad_header_erased": app_header == b"\xff" * 16,
                         "cold_screen": "Home" if name == "stock" else "Install OS & Apps"}

    secure_stops = {}
    if args.trace_secure:
        for name, address in (("signature_verifier", "100be010"),
                              ("app_failure", "100d8348")):
            flash = output / f"{name}.flash"
            shutil.copyfile(baseline, flash)
            response = run(output / f"{name}.txt", str(sender), str(bundle),
                           str(flash), str(output / "modified.84pk2"), "UNUSED",
                           str(output / f"{name}.state"), "--package-file",
                           env={**os.environ, "EVO_PACKAGE_BREAK": address})
            report = response.stdout + response.stderr
            if (response.returncode == 0
                    or f"guest transfer stop pc=0x{address}" not in report
                    or f"package rejected after {len(package)} bytes; TX Z" not in report):
                raise RuntimeError(f"{name} secure stop changed: {report[-500:]}")
            if name == "app_failure" and "r4=0x002f4390" not in report:
                raise RuntimeError("app failure did not identify the SmartPad record")
            secure_stops[name] = f"0x{address}"

    summary = {"bundle_sha256": hashlib.sha256(bundle.read_bytes()).hexdigest(),
               "package_bytes": len(package), "modified_smartpad_payload_vma": f"0x{SMARTPAD_PROBE:08x}",
               "modified_smartpad_digest": digest, "results": results,
               "secure_stops": secure_stops,
               "evidence_dir": str(output),
               "scope": "guest USB update on disposable emulator flash; no hardware transfer"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
