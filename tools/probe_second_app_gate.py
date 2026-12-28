"""Trace ordinary App variable transfer past two temporary emulator type gates.

The byte patches are research controls applied after guest boot and restored
before saving disposable flash. They are not guest-reachable or hardware code.
"""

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

from audit_launcher_registry import ROOT, audit
from build_unsigned_app_image import build_image
from probe_app_transfer import cbor
from probe_launcher_capacity import read_ram
from validate_archive_wrap import HOME_SHA256


HEADER = 0x00FFFFD4
GATES = ((0x003B0794, bytes.fromhex("70b52449")),
         (0x004E06E6, bytes.fromhex("56d0")))


def run(path: Path, *command: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                            timeout=120, env=env)
    path.write_text(result.stdout + result.stderr, encoding="utf-8")
    return result


def candidate(name: str, image: bytes) -> bytes:
    tokens = b"".join(struct.pack("<H", 0xE800 + ord(char) - ord("A"))
                      for char in name)
    return cbor({"metaData": {"type": 11, "version": 1,
                               "name": tokens, "flags": 1},
                 "version": 1, "size": len(image), "data": image})


def check_record(original: bytes, current: bytes, image: bytes) -> int:
    length = len(image) + 8
    start = HEADER - length
    meta = 16 + HEADER
    if (current[meta:meta + 4] != b"2TE#" or current[meta + 4] != 0xFF or
            struct.unpack_from("<II", current, meta + 12) != (18, length) or
            current[16 + start:16 + start + 8] != bytes.fromhex("0100000001120000") or
            current[16 + start + 8:16 + HEADER] != image or
            current[16 + 0x680000:16 + start] != original[16 + 0x680000:16 + start] or
            current[16 + HEADER + 44:16 + 0x1000000] !=
            original[16 + HEADER + 44:16 + 0x1000000]):
        raise RuntimeError("guest did not store the exact type-18 App variable")
    return start + 8


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, default=ROOT /
                        "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--cli", type=Path, default=ROOT.parent /
                        "ti84evo-emu/target/release/evo-cli.exe")
    parser.add_argument("--sender", type=Path, default=ROOT /
                        "target/release/evo-jailbreak.exe")
    args = parser.parse_args()
    bundle, cli, sender = args.bundle.resolve(), args.cli.resolve(), args.sender.resolve()
    firmware = audit(bundle)
    if not cli.is_file() or not sender.is_file():
        parser.error("build evo-jailbreak --release and provide the emulator CLI")
    output_root = ROOT / ".build"
    output_root.mkdir(exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix="two-app-gates-", dir=output_root))
    stock_flash = output / "stock.flash"
    provision = run(output / "provision.txt", str(cli), "provision", str(bundle),
                    "--flash-file", str(stock_flash))
    if provision.returncode:
        raise RuntimeError("emulator provisioning failed")
    original = stock_flash.read_bytes()
    if original[:8] != b"EVOFLASH":
        raise RuntimeError("unexpected emulator flash format")
    for address, expected in GATES:
        if original[16 + address:16 + address + len(expected)] != expected:
            raise RuntimeError(f"OS gate changed at {address:#x}")
    signed_base = 16 + 0x00674350
    header_size, protected_size, body_size = struct.unpack_from(
        "<HHI", original, signed_base + 8)
    regular = signed_base + header_size + protected_size + body_size
    regular_magic, regular_size = struct.unpack_from("<HH", original, regular)
    if (header_size, regular_magic, regular_size) != (64, 0x6907, 464):
        raise RuntimeError("unexpected stock SmartPad image layout")
    signed = original[signed_base:regular + regular_size]
    first, _ = build_image(ROOT / "payload/evo_color_app.c", output / "color-size",
                           0x00FFF000, name="EvoColor", app_id=0xBA)
    unsigned_vma = HEADER - len(first)
    unsigned, unsigned_manifest = build_image(
        ROOT / "payload/evo_color_app.c", output / "color-final",
        unsigned_vma, name="EvoColor", app_id=0xBA)
    if len(unsigned) != len(first) or unsigned_manifest["signature_tlv_present"]:
        raise RuntimeError("unexpected unsigned image layout")
    files = {"signed": ("APPTEST", signed),
             "unsigned": ("COLORAPP", unsigned)}
    for label, (name, image) in files.items():
        (output / f"{label}.8ek2").write_bytes(candidate(name, image))
    cases = (("unpatched", "signed", False, False),
             ("first_gate", "signed", True, False),
             ("both_signed", "signed", True, True),
             ("both_unsigned", "unsigned", True, True))
    results = {}
    for label, image_label, first_gate, second_gate in cases:
        name, image = files[image_label]
        flash = output / f"{label}.flash"
        shutil.copyfile(stock_flash, flash)
        env = os.environ.copy()
        if first_gate:
            env["EVO_APP_DEBUG_GATE_PATCH"] = "1"
        if second_gate:
            env["EVO_APP_DEBUG_SECOND_GATE_PATCH"] = "1"
        if image_label == "unsigned":
            env["EVO_APP_BREAK"] = "100be010"
        response = run(output / f"{label}-send.txt", str(sender), str(bundle),
                       str(flash), str(output / f"{image_label}.8ek2"), name,
                       str(output / f"{label}.state"), "--app-file", env=env)
        report = response.stdout + response.stderr
        current = flash.read_bytes()
        if (current[16 + 0x380000:16 + 0x680000] !=
                original[16 + 0x380000:16 + 0x680000] or
                any(current[16 + address:16 + address + len(expected)] != expected
                    for address, expected in GATES)):
            raise RuntimeError(f"{label} changed signed images or retained a debug patch")
        if not second_gate:
            if (response.returncode == 0 or 'Remote("CN")' not in report or
                    current[16 + 0x680000:16 + 0x1000000] !=
                    original[16 + 0x680000:16 + 0x1000000]):
                raise RuntimeError(f"{label} did not reproduce the App rejection")
            results[label] = {"response": "CN", "archive_image_stored": False}
            continue
        if response.returncode or "sent " not in report:
            raise RuntimeError(f"{label} transfer did not finish: {report[-500:]}")
        image_vma = check_record(original, current, image)
        if image_label == "unsigned" and "guest app transfer stop" in report:
            raise RuntimeError("unsigned image reached the secure verifier breakpoint")
        results[label] = {"response": "accepted variable transfer",
                          "archive_image_stored": True,
                          "image_vma": f"0x{image_vma:08x}",
                          "image_sha256": hashlib.sha256(image).hexdigest()}
        cold_flash = output / f"{label}-cold.flash"
        shutil.copyfile(flash, cold_flash)
        state = output / f"{label}-cold.state"
        screen = output / f"{label}-cold.png"
        cold = run(output / f"{label}-cold.txt", str(cli), "run", str(bundle),
                   "--flash-file", str(cold_flash), "--max-cycles", "700000000",
                   "--save-state", str(state), "--screenshot", str(screen))
        if (cold.returncode or "resets: 0 " not in cold.stdout + cold.stderr or
                hashlib.sha256(screen.read_bytes()).hexdigest() != HOME_SHA256 or
                cold_flash.read_bytes()[16 + image_vma:16 + image_vma + len(image)] != image):
            raise RuntimeError(f"{label} did not cold-boot with the stored image")
        launchers = struct.unpack("<9I", read_ram(cli, bundle, cold_flash,
                                                  state)["launchers"])
        if (launchers[0] != 0 or
                any(launchers[entry["index"]] != int(entry["record"], 16)
                    for entry in firmware["records"])):
            raise RuntimeError(f"{label} unexpectedly changed App launchers")
        results[label]["cold_boot_home_without_new_launcher"] = True
    for label, name in (("both_signed", "APPTEST"),
                        ("both_unsigned", "COLORAPP")):
        directory_flash = output / f"{label}-directory.flash"
        shutil.copyfile(output / f"{label}.flash", directory_flash)
        directory = run(output / f"{label}-directory.txt", str(sender), str(bundle),
                        str(directory_flash), str(output / f"{label}-directory.cbor"),
                        "UNUSED", str(output / f"{label}-directory.state"),
                        "--app-directory")
        if directory.returncode or name in directory.stdout:
            raise RuntimeError(f"{label} App variable directory behavior changed")
        results[label]["listed_in_variable_directory"] = False
    summary = {"stock_signed_smartpad_bytes": len(signed),
               "original_unsigned_evocolor_bytes": len(unsigned),
               "unsigned_image_has_signature_tlv": False,
               "secure_verifier_breakpoint_not_reached_during_unsigned_transfer": True,
               "cases": results,
               "evidence_dir": str(output),
               "scope": "two temporary post-boot emulator patches; no guest-reachable bypass, hardware test, or OS App install"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
