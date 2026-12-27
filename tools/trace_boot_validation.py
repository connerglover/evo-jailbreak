"""Read secure image-validation results for disposable Evo emulator flash copies."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import socket
import struct
import subprocess
import tempfile

from audit_launcher_registry import APP_RECORDS, ROOT, audit


BREAKPOINT = "00105e4a"  # BSP instruction immediately after the secure call.
EVENTS = (0, 0x13, 0x12, 0x10, 0x11, 0x14, 0x14, 0x14)
SMARTPAD_HEADER_VMA = APP_RECORDS[-1][0] - 0x40
SMARTPAD_PAYLOAD_PROBE_VMA = 0x00674700
SMARTPAD_SIGNATURE_TLV_TYPE_VMA = 0x006747D8


def rehash_smartpad(raw: bytearray) -> str:
    """Alter one payload byte and replace only its MCUboot SHA-256 TLV."""
    flash_header = 16
    base = flash_header + SMARTPAD_HEADER_VMA
    header_size, protected_size, image_size = struct.unpack_from("<HHI", raw, base + 8)
    protected = base + header_size + image_size
    protected_magic, protected_total = struct.unpack_from("<HH", raw, protected)
    regular = protected + protected_size
    regular_magic, regular_total = struct.unpack_from("<HH", raw, regular)
    digest_type, digest_size = struct.unpack_from("<HH", raw, regular + 4)
    if ((header_size, protected_magic, protected_total, regular_magic,
         digest_type, digest_size) != (0x40, 0x6908, protected_size, 0x6907, 0x10, 32)
            or regular + regular_total > len(raw)):
        raise ValueError("unexpected SmartPad MCUboot header or TLV layout")
    digest_at = regular + 8
    if hashlib.sha256(raw[base:regular]).digest() != raw[digest_at:digest_at + 32]:
        raise ValueError("stock SmartPad digest does not match image")
    probe_at = flash_header + SMARTPAD_PAYLOAD_PROBE_VMA
    if not base + header_size <= probe_at < protected:
        raise ValueError("probe byte is outside SmartPad payload")
    raw[probe_at] ^= 1
    digest = hashlib.sha256(raw[base:regular]).digest()
    raw[digest_at:digest_at + 32] = digest
    return digest.hex()


def run(*command: str) -> str:
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=120)
    report = result.stdout + result.stderr
    if result.returncode:
        raise RuntimeError(f"{command[0]} exited {result.returncode}: {report[-500:]}")
    return report


def rsp_packet(sock: socket.socket, body: str) -> str:
    raw = body.encode("ascii")
    sock.sendall(b"$" + raw + b"#" + f"{sum(raw) & 255:02x}".encode("ascii"))
    while (start := sock.recv(1)) != b"$":
        if not start:
            raise ConnectionError("GDB stub closed before response")
    encoded = bytearray()
    while (next_byte := sock.recv(1)) != b"#":
        if not next_byte:
            raise ConnectionError("GDB stub closed during response")
        encoded.extend(next_byte)
    checksum = b""
    while len(checksum) < 2:
        part = sock.recv(2 - len(checksum))
        if not part:
            raise ConnectionError("GDB stub closed during checksum")
        checksum += part
    if int(checksum, 16) != sum(encoded) & 255:
        raise ValueError("GDB stub response checksum mismatch")
    sock.sendall(b"+")
    result = bytearray()
    index = 0
    while index < len(encoded):
        byte = encoded[index]
        if byte == ord("*"):
            index += 1
            result.extend(result[-1:] * (encoded[index] - 29))
        else:
            result.append(byte)
        index += 1
    return result.decode("ascii")


def read_registers(cli: Path, bundle: Path, flash: Path, state: Path,
                   registers: tuple[int, ...]) -> dict[int, int]:
    process = subprocess.Popen(
        [str(cli), "run", str(bundle), "--flash-file", str(flash),
         "--load-state", str(state), "--gdb", "0"],
        cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    try:
        assert process.stderr is not None
        announcement = process.stderr.readline()
        match = re.search(r"127\.0\.0\.1:(\d+)", announcement)
        if not match:
            raise RuntimeError(f"GDB stub did not announce a port: {announcement}")
        with socket.create_connection(("127.0.0.1", int(match[1])), timeout=10) as sock:
            sock.settimeout(10)
            values = {}
            for register in registers:
                hex_bytes = rsp_packet(sock, f"p{register:x}")
                if len(hex_bytes) != 8:
                    raise ValueError(f"unexpected r{register} response: {hex_bytes!r}")
                values[register] = int.from_bytes(bytes.fromhex(hex_bytes), "little")
            rsp_packet(sock, "D")
        return values
    finally:
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, default=ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--cli", type=Path, default=ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe")
    args = parser.parse_args()
    bundle, cli = args.bundle.resolve(), args.cli.resolve()
    audit(bundle)
    if not cli.is_file():
        parser.error(f"build the sibling emulator first: {cli}")
    output_root = ROOT / ".build"
    output_root.mkdir(exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix="boot-validation-", dir=output_root))
    stock = output / "stock.evoflash"
    (output / "provision.txt").write_text(
        run(str(cli), "provision", str(bundle), "--flash-file", str(stock)), encoding="utf-8")

    results = {}
    for name, address in (("stock", None), ("os", 0x00500000),
                          ("smartpad_header", SMARTPAD_HEADER_VMA + 0x10),
                          ("smartpad", SMARTPAD_PAYLOAD_PROBE_VMA),
                          ("smartpad_rehashed", SMARTPAD_PAYLOAD_PROBE_VMA),
                          ("smartpad_signature_tag", SMARTPAD_PAYLOAD_PROBE_VMA)):
        flash = output / f"{name}.evoflash"
        if flash != stock:
            shutil.copyfile(stock, flash)
        if address is not None:
            raw = bytearray(flash.read_bytes())
            if raw[:8] != b"EVOFLASH" or len(raw) < 16 + 0x01000000:
                raise ValueError("unexpected emulator flash format")
            new_digest = rehash_smartpad(raw) if name in (
                "smartpad_rehashed", "smartpad_signature_tag") else None
            if new_digest is None:
                raw[16 + address] ^= 1
            if name == "smartpad_signature_tag":
                tag_at = 16 + SMARTPAD_SIGNATURE_TLV_TYPE_VMA
                if struct.unpack_from("<H", raw, tag_at)[0] != 0x23:
                    raise ValueError("unexpected stock SmartPad signature TLV type")
                struct.pack_into("<H", raw, tag_at, 0x24)
            flash.write_bytes(raw)
        state = output / f"{name}.state"
        command = [str(cli), "run", str(bundle), "--flash-file", str(flash),
                   "--break", BREAKPOINT, "--max-cycles", "700000000",
                   "--save-state", str(state)]
        if name in ("smartpad_rehashed", "smartpad_signature_tag"):
            command += ["--trace-range", "100bdbb8..100bde58"]
        report = run(*command)
        (output / f"{name}.txt").write_text(report, encoding="utf-8")
        if f"stop: breakpoint pc=0x{BREAKPOINT}" not in report or "resets: 0" not in report:
            raise RuntimeError(f"validation breakpoint not reached for {name}: {report[-400:]}")
        status = read_registers(cli, bundle, flash, state, (0,))[0]
        if status >= len(EVENTS):
            raise RuntimeError(f"unmapped secure validation status {status} for {name}")
        results[name] = {"validation_status": status, "bsp_event": hex(EVENTS[status]),
                         "changed_flash_address": hex(address) if address is not None else None}
        if name == "smartpad_rehashed":
            digest_matches = report.count("S 100bdcc4: beq 0x100bdc74")
            digest_mismatches = report.count("S 100bdcc6: b 0x100bdc68")
            signature_calls = report.count("S 100bdbc4: bl 0x100be010")
            if (status, digest_matches, digest_mismatches, signature_calls) != (4, 9, 0, 9):
                raise RuntimeError("rehashed SmartPad did not reach the expected signature gate")
            results[name].update({"recomputed_sha256": new_digest,
                                  "digest_matches": digest_matches,
                                  "digest_mismatches": digest_mismatches,
                                  "signature_verifier_calls": signature_calls,
                                  "original_signature_retained": True})
        if name == "smartpad_signature_tag":
            digest_matches = report.count("S 100bdcc4: beq 0x100bdc74")
            signature_calls = report.count("S 100bdbc4: bl 0x100be010")
            gate_visits = report.count("S 100bde14: cmp")
            if (status, digest_matches, signature_calls, gate_visits) != (4, 9, 8, 9):
                raise RuntimeError("missing SmartPad signature did not take the expected rejection path")
            results[name].update({"recomputed_sha256": new_digest,
                                  "signature_tlv_type": "0x24 instead of 0x23",
                                  "digest_matches": digest_matches,
                                  "signature_verifier_calls": signature_calls,
                                  "post_digest_gate_visits": gate_visits})
        if name == "stock":
            tlv_trace = run(str(cli), "run", str(bundle), "--flash-file", str(flash),
                             "--break", "00114142", "--max-cycles", "700000000",
                             "--trace-range", "100bdbb8..100bde58")
            (output / "stock-post-digest.txt").write_text(tlv_trace, encoding="utf-8")
            compare_calls = tlv_trace.count("S 100bddf4: bl 0x100c877c")
            signature_calls = tlv_trace.count("S 100bdbc4: bl 0x100be010")
            gate_visits = tlv_trace.count("S 100bde14: cmp")
            if ("stop: breakpoint pc=0x00114142" not in tlv_trace or
                    (compare_calls, signature_calls, gate_visits) != (18, 9, 9)):
                raise RuntimeError(f"unexpected stock TLV path: {compare_calls}, "
                                   f"{signature_calls}, {gate_visits}")
            results[name]["post_digest_byte_comparisons"] = compare_calls
            results[name]["signature_verifier_calls"] = signature_calls
            results[name]["post_digest_gate_visits"] = gate_visits
        if name in ("smartpad_header", "smartpad"):
            failure_state = output / f"{name}-digest-failure.state"
            failure_trace = run(str(cli), "run", str(bundle), "--flash-file", str(flash),
                                "--break", "100d8348", "--max-cycles", "700000000",
                                "--trace-range", "100bdc9c..100bdcc8",
                                "--save-state", str(failure_state))
            (output / f"{name}-digest-failure.txt").write_text(failure_trace, encoding="utf-8")
            if ("stop: breakpoint pc=0x100d8348" not in failure_trace or
                    "S 100bdcc6: b 0x100bdc68" not in failure_trace):
                raise RuntimeError(f"digest mismatch path not reached for {name}")
            registers = read_registers(cli, bundle, flash, failure_state, (4, 7))
            if registers != {4: 0x2F4390, 7: 7}:
                raise RuntimeError(f"wrong app failed validation for {name}: {registers}")
            results[name]["sha256_digest_mismatch_branch_seen"] = True
            results[name]["failing_app_index_zero_based"] = registers[7]
        if name in ("smartpad_rehashed", "smartpad_signature_tag"):
            failure_state = output / f"{name}-signature-failure.state"
            failure_report = run(str(cli), "run", str(bundle), "--flash-file", str(flash),
                                 "--break", "100d8348", "--max-cycles", "700000000",
                                 "--save-state", str(failure_state))
            (output / f"{name}-signature-failure.txt").write_text(
                failure_report, encoding="utf-8")
            if "stop: breakpoint pc=0x100d8348" not in failure_report:
                raise RuntimeError(f"{name} did not reach app validation failure")
            registers = read_registers(cli, bundle, flash, failure_state, (4, 7))
            if registers != {4: 0x2F4390, 7: 7}:
                raise RuntimeError(f"wrong app failed for {name}: {registers}")
            results[name]["failing_app_index_zero_based"] = registers[7]
    if (results["stock"]["validation_status"] != 0 or
            results["os"]["validation_status"] == 0 or
            results["smartpad"]["validation_status"] == 0):
        raise RuntimeError(f"unexpected image validation results: {results}")
    summary = {"firmware_version": "7.1.0.4421", "results": results,
               "evidence_dir": str(output),
               "scope": "secure-service return observed in emulator; disposable flash only"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
