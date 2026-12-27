"""Send a candidate stock App variable through guest USB on disposable flash.

The CBOR envelope is a hypothesis, not a confirmed TI app-file format. A CN
response does not by itself identify whether the guest rejected its format,
identity, or signature.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile

from audit_launcher_registry import ROOT, audit


SMARTPAD_HEADER = 0x00674350
HOME_SHA256 = "a9e46fe62a7024878c4efe26ccd08f247e0ab0c06e2983e6d41504fce91b8e44"


def cbor_head(major: int, size: int) -> bytes:
    if size < 24:
        return bytes([(major << 5) | size])
    if size < 256:
        return bytes([(major << 5) | 24, size])
    if size < 65536:
        return bytes([(major << 5) | 25]) + struct.pack(">H", size)
    return bytes([(major << 5) | 26]) + struct.pack(">I", size)


def cbor(value: object) -> bytes:
    if isinstance(value, int):
        return cbor_head(0, value)
    if isinstance(value, str):
        raw = value.encode("utf-8")
        return cbor_head(3, len(raw)) + raw
    if isinstance(value, bytes):
        return cbor_head(2, len(value)) + value
    if isinstance(value, dict):
        return cbor_head(5, len(value)) + b"".join(
            cbor(key) + cbor(item) for key, item in value.items()
        )
    raise TypeError(type(value))


def run(path: Path, *command: str,
        env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                            timeout=120, env=env)
    path.write_text(result.stdout + result.stderr, encoding="utf-8")
    return result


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
            parser.error(f"build the emulator CLI and this crate first: {binary}")

    output_root = ROOT / ".build"
    output_root.mkdir(exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix="app-transfer-", dir=output_root))
    stock = output / "stock.flash"
    if run(output / "provision.txt", str(cli), "provision", str(bundle),
           "--flash-file", str(stock)).returncode:
        raise RuntimeError("emulator provisioning failed")
    raw = stock.read_bytes()
    if raw[:8] != b"EVOFLASH":
        raise RuntimeError("unexpected emulator flash format")
    base = 16 + SMARTPAD_HEADER
    header_size, protected_size, image_size = struct.unpack_from("<HHI", raw, base + 8)
    regular = base + header_size + image_size + protected_size
    regular_magic, regular_size = struct.unpack_from("<HH", raw, regular)
    if header_size != 0x40 or regular_magic != 0x6907 or regular_size != 0x1d0:
        raise RuntimeError("unexpected SmartPad image layout")
    image = raw[base:regular + regular_size]

    results = {}
    for name in ("SMARTPAD", "APPTEST"):
        flash = output / f"{name}.flash"
        shutil.copyfile(stock, flash)
        tokens = b"".join(struct.pack("<H", 0xe800 + ord(char) - ord("A")) for char in name)
        candidate = cbor({"metaData": {"type": 11, "version": 1,
                                            "name": tokens, "flags": 1},
                          "version": 1, "size": len(image), "data": image})
        file = output / f"{name}.8ek2"
        file.write_bytes(candidate)
        state = output / f"{name}.state"
        response = run(output / f"{name}-send.txt", str(sender), str(bundle),
                       str(flash), str(file), name, str(state), "--app-file")
        report = response.stdout + response.stderr
        if (response.returncode == 0 or 'Remote("CN")' not in report
                or "TX B sequence" not in report or "RX E sequence" not in report):
            raise RuntimeError(f"unexpected {name} transfer result: {report[-500:]}")
        if not state.is_file() or flash.read_bytes().count(image) != 1:
            raise RuntimeError(f"{name} rejected-state capture or stock image changed")
        results[name] = {"response": "CN after transfer data and end packets",
                         "stock_image_copies_after_rejection": 1,
                         "flash_sha256_after_rejection": hashlib.sha256(flash.read_bytes()).hexdigest()}

    rejection_breakpoints = {
        "secure_signature_verifier": 0x100BE010,
        "archive_variable_constructor": 0x00384A5C,
    }
    rejection_trace = {}
    for label, address in rejection_breakpoints.items():
        flash = output / f"{label}.flash"
        shutil.copyfile(stock, flash)
        state = output / f"{label}.state"
        response = run(output / f"{label}.txt", str(sender), str(bundle), str(flash),
                       str(output / "APPTEST.8ek2"), "APPTEST", str(state),
                       "--app-file", env={**os.environ, "EVO_APP_BREAK": f"{address:08x}"})
        report = response.stdout + response.stderr
        if (response.returncode == 0 or 'Remote("CN")' not in report
                or "guest app transfer stop pc=" not in report
                or f"guest app transfer stop pc=0x{address:08x}" in report
                or not state.is_file() or flash.read_bytes().count(image) != 1):
            raise RuntimeError(f"unexpected {label} trace: {report[-500:]}")
        rejection_trace[label] = {"breakpoint": f"0x{address:08x}",
                                  "reached_before_cn": False}

    # These stops bracket the actual early failure on OS 7.1.0.4421. The
    # transfer metadata says type 11, which the OS maps to internal type 18;
    # its Archive eligibility check returns false before the image is opened.
    decision_stops = {
        "decoded_external_type": (0x003A26DC, "r0", 11),
        "mapped_internal_type": (0x004A6190, "r4", 18),
        "archive_eligibility": (0x004A5B00, "r0", 0),
        "rejection_error": (0x004A6314, "r0", 0x5B),
    }
    if raw[16 + 0x44A938 + 11] != 18:
        raise RuntimeError("unexpected external-to-internal App type mapping")
    decision_trace = {}
    for label, (address, register, expected) in decision_stops.items():
        flash = output / f"{label}.flash"
        shutil.copyfile(stock, flash)
        state = output / f"{label}.state"
        response = run(output / f"{label}.txt", str(sender), str(bundle), str(flash),
                       str(output / "APPTEST.8ek2"), "APPTEST", str(state),
                       "--app-file", env={**os.environ, "EVO_APP_BREAK": f"{address:08x}"})
        report = response.stdout + response.stderr
        stop = re.search(r"guest app transfer stop pc=0x([0-9a-f]+) "
                         r"r0=0x([0-9a-f]+).* r4=0x([0-9a-f]+)", report)
        if (response.returncode == 0 or stop is None
                or int(stop.group(1), 16) != address
                or int(stop.group({"r0": 2, "r4": 3}[register]), 16) != expected
                or not state.is_file() or flash.read_bytes().count(image) != 1):
            raise RuntimeError(f"unexpected {label} decision: {report[-500:]}")
        decision_trace[label] = {"pc": f"0x{address:08x}",
                                 register: f"0x{expected:08x}"}

    # A temporary debugger patch, applied only after boot and restored before
    # flash save, proves the first gate is not the only App restriction.
    gate_address = 0x003B0794
    gate_bytes = raw[16 + gate_address:16 + gate_address + 4]
    if gate_bytes != bytes.fromhex("70b52449"):
        raise RuntimeError("unexpected App Archive gate instruction bytes")
    debug_flash = output / "debug-gate.flash"
    shutil.copyfile(stock, debug_flash)
    debug_state = output / "debug-gate.state"
    debug_env = {**os.environ, "EVO_APP_DEBUG_GATE_PATCH": "1"}
    debug_response = run(output / "debug-gate.txt", str(sender), str(bundle),
                         str(debug_flash), str(output / "APPTEST.8ek2"), "APPTEST",
                         str(debug_state), "--app-file", env=debug_env)
    debug_report = debug_response.stdout + debug_response.stderr
    if (debug_response.returncode == 0 or 'Remote("CN")' not in debug_report
            or "emulator debug patch active" not in debug_report
            or debug_flash.read_bytes() != (output / "APPTEST.flash").read_bytes()
            or debug_flash.read_bytes()[16 + gate_address:16 + gate_address + 4] != gate_bytes):
        raise RuntimeError(f"debug gate patch produced unexpected result: {debug_report[-500:]}")
    debug_stops = {
        "eligibility_after_debug_patch": (0x004A5B00, 1),
        "explicit_app_exclusion": (0x004E0796, 18),
    }
    debug_trace = {}
    for label, (address, expected_r0) in debug_stops.items():
        flash = output / f"{label}.flash"
        shutil.copyfile(stock, flash)
        state = output / f"{label}.state"
        response = run(output / f"{label}.txt", str(sender), str(bundle), str(flash),
                       str(output / "APPTEST.8ek2"), "APPTEST", str(state),
                       "--app-file", env={**debug_env, "EVO_APP_BREAK": f"{address:08x}"})
        report = response.stdout + response.stderr
        stop = re.search(r"guest app transfer stop pc=0x([0-9a-f]+) "
                         r"r0=0x([0-9a-f]+)", report)
        if (response.returncode == 0 or stop is None
                or int(stop.group(1), 16) != address
                or int(stop.group(2), 16) != expected_r0
                or flash.read_bytes()[16 + gate_address:16 + gate_address + 4] != gate_bytes):
            raise RuntimeError(f"unexpected {label} debug trace: {report[-500:]}")
        debug_trace[label] = {"pc": f"0x{address:08x}",
                              "r0": f"0x{expected_r0:08x}"}

    screenshot = output / "APPTEST-cold.png"
    cold = run(output / "APPTEST-cold.txt", str(cli), "run", str(bundle),
               "--flash-file", str(output / "APPTEST.flash"),
               "--max-cycles", "700000000", "--screenshot", str(screenshot))
    if (cold.returncode or "stop: cycle-limit" not in cold.stdout
            or "resets: 0" not in cold.stdout
            or hashlib.sha256(screenshot.read_bytes()).hexdigest() != HOME_SHA256):
        raise RuntimeError("rejected APPTEST flash did not cold-boot to stock Home")

    summary = {"stock_app": "SmartPad", "stock_image_vma": f"0x{SMARTPAD_HEADER:08x}",
               "stock_image_bytes": len(image), "candidate_format": "CBOR App type 11 with raw stock MCUboot image data",
               "results": results, "rejected_app_cold_boot_reached_stock_home": True,
               "rejection_trace": rejection_trace,
               "decision_trace": decision_trace,
               "external_app_type": 11, "internal_app_type": 18,
               "error_code_before_cn": "0x5b",
               "debug_patch_scope": "emulator host only, after boot, restored before flash save",
               "debug_gate_path": debug_trace,
               "debug_gate_result": "CN at explicit internal App type 18 exclusion",
               "evidence_dir": str(output),
               "scope": "candidate envelope on disposable emulator flash; no verified native app format or hardware test"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
