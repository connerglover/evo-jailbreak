"""Forge a second Archive record through the guest native exploit in emulation.

The generated program abuses an oversized record and is unsafe for hardware.
Only disposable emulator flash files are used.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

from audit_launcher_registry import ROOT, audit
from validate_archive_wrap import HOME_SHA256, KEYS, run


HEADER = 0x00FFFFD4
FAKE_HEADER = HEADER - 44
TEMPLATE = ROOT / "payload/archive_forge_record.S.in"
SOURCE_MARKER = b"EVO_FORGED_ARCHIVE_MARKER"
OUTSIDE_TARGET = 0x0067F000
OUTSIDE_RESULT_SHA256 = "a3a21fd20eece7b5c5c1158aeda85560ff0a3edff5f04b066064a83a1ccfa8af"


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
    output = Path(tempfile.mkdtemp(prefix="archive-forge-", dir=output_root))
    baseline = output / "baseline.flash"
    run(output / "provision.txt", str(cli), "provision", str(bundle), "--flash-file", str(baseline))

    # Ask the guest OS to create a legitimate archived Python record to copy.
    source_flash = output / "source.flash"
    shutil.copyfile(baseline, source_flash)
    source = output / "BOOTMARK.py"
    source.write_bytes(b"# " + SOURCE_MARKER + b"\nx=42\n")
    run(output / "source-send.txt", str(sender), str(bundle), str(source_flash),
        str(source), "BOOTMARK", str(output / "source.state"), "--archive")
    original = source_flash.read_bytes()
    if original[:8] != b"EVOFLASH" or original.count(source.read_bytes()) != 1:
        raise RuntimeError("source Archive record was not created")
    if original[16 + HEADER:16 + HEADER + 4] != b"2TE#":
        raise RuntimeError("source record header moved")
    original_length = struct.unpack_from("<I", original, 16 + HEADER + 16)[0]
    original_start = HEADER - ((original_length + 3) & ~3)
    record = original[16 + original_start:16 + HEADER + 44]
    if len(record) != HEADER + 44 - original_start or len(record) > 512:
        raise RuntimeError("source record size outside expected range")
    fake_start = FAKE_HEADER - (HEADER - original_start)
    offset = (fake_start - HEADER) & 0xFFFFFFFF
    if (offset + len(record)) & 0xFFFFFFFF != 0:
        raise RuntimeError("wrapped write does not end at giant record header")
    if baseline.read_bytes()[16 + fake_start:16 + HEADER] != b"\xff" * len(record):
        raise RuntimeError("target Archive area is not erased")

    template = TEMPLATE.read_text(encoding="utf-8")
    encoded = "\n".join("    .byte " + ",".join(f"0x{byte:02x}" for byte in record[i:i + 16])
                        for i in range(0, len(record), 16))
    asm = template.replace("@RECORD_SIZE@", str(len(record)))
    asm = asm.replace("@WRITE_OFFSET@", f"0x{offset:08x}").replace("@RECORD_BYTES@", encoded)
    if "@RECORD_" in asm or "@WRITE_" in asm:
        raise RuntimeError("unfilled assembly placeholder")
    probe = output / "probe.S"
    probe.write_text(asm, encoding="utf-8")
    program = output / "FORGE.py"
    run(output / "build.txt", "python", str(ROOT / "tools/build.py"),
        str(probe), "--output", str(program))

    flash = output / "guest.flash"
    shutil.copyfile(baseline, flash)
    state = output / "sent.state"
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(program), "FORGE", str(state))
    trace = run(output / "trace.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(state),
        "--keys", KEYS, "--max-cycles", "650000000",
        "--trace-range", "20000000..20180000",
        "--screenshot", str(output / "result.png"))
    if "resets: 0" not in trace or "stop: cycle-limit" not in trace or "movs r0, #85" not in trace:
        raise RuntimeError("native record forge did not return success")
    raw = flash.read_bytes()
    giant = raw[16 + HEADER:16 + HEADER + 44]
    if giant[:4] != b"2TE#" or giant[4] != 0xff or struct.unpack_from("<I", giant, 16)[0] != 0xffffffff:
        raise RuntimeError("giant record is missing")
    if raw[16 + fake_start:16 + HEADER] != record:
        raise RuntimeError("guest Archive write did not forge the exact source record")

    screenshot = output / "cold.png"
    cold = run(output / "cold.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--max-cycles", "700000000",
        "--screenshot", str(screenshot))
    if "resets: 0" not in cold or hashlib.sha256(screenshot.read_bytes()).hexdigest() != HOME_SHA256:
        raise RuntimeError("forged flash did not cold-boot to Home")
    marker_offset = record.find(SOURCE_MARKER)
    if marker_offset < 0:
        raise RuntimeError("source marker missing from copied Archive record")
    marker_at = fake_start + marker_offset
    watched_flash = output / "source-watch.flash"
    shutil.copyfile(flash, watched_flash)
    watched = run(output / "source-watch.txt", str(cli), "run", str(bundle),
                  "--flash-file", str(watched_flash), "--max-cycles", "700000000",
                  "--watch-read", f"{marker_at:08x}..{marker_at + len(SOURCE_MARKER):08x}")
    if "stop: cycle-limit" not in watched or "resets: 0" not in watched:
        raise RuntimeError("forged Python source was read during cold boot")
    directory = run(output / "directory.txt", str(sender), str(bundle), str(flash),
        str(output / "directory.cbor"), "UNUSED", str(output / "directory.state"),
        "--app-directory")
    if "BOOTMARK type=15 archived=true" not in directory:
        raise RuntimeError("forged record was not listed after cold boot")

    # The lower flash writer also accepts the same Archive bytes directly,
    # without the oversized allocation or the scanner's wrapped step.
    direct_template = (ROOT / "payload/archive_direct_forge.S.in").read_text(encoding="utf-8")
    direct_asm = direct_template.replace("@TARGET@", f"0x{original_start:08x}")
    direct_asm = direct_asm.replace("@SIZE@", str(len(record)))
    direct_asm = direct_asm.replace("@RECORD_BYTES@", encoded)
    if "@TARGET@" in direct_asm or "@SIZE@" in direct_asm or "@RECORD_BYTES@" in direct_asm:
        raise RuntimeError("unfilled direct assembly placeholder")
    direct_probe = output / "direct-probe.S"
    direct_probe.write_text(direct_asm, encoding="utf-8")
    direct_program = output / "DIRECT.py"
    run(output / "direct-build.txt", "python", str(ROOT / "tools/build.py"),
        str(direct_probe), "--output", str(direct_program))
    direct_flash = output / "direct.flash"
    shutil.copyfile(baseline, direct_flash)
    direct_state = output / "direct-sent.state"
    run(output / "direct-send.txt", str(sender), str(bundle), str(direct_flash),
        str(direct_program), "DIRECT", str(direct_state))
    direct_trace = run(output / "direct-trace.txt", str(cli), "run", str(bundle),
        "--flash-file", str(direct_flash), "--load-state", str(direct_state),
        "--keys", KEYS, "--max-cycles", "650000000",
        "--screenshot", str(output / "direct-result.png"))
    if "resets: 0" not in direct_trace or "stop: cycle-limit" not in direct_trace:
        raise RuntimeError("direct Archive forge did not return normally")
    direct_raw = direct_flash.read_bytes()
    if direct_raw[16 + original_start:16 + HEADER + 44] != record:
        raise RuntimeError("direct Archive writer did not forge the exact source record")
    if direct_raw[16 + fake_start:16 + original_start] != b"\xff" * (original_start - fake_start):
        raise RuntimeError("direct forge unexpectedly wrote before the record")
    direct_cold = run(output / "direct-cold.txt", str(cli), "run", str(bundle),
        "--flash-file", str(direct_flash), "--max-cycles", "700000000",
        "--screenshot", str(output / "direct-cold.png"))
    if ("resets: 0" not in direct_cold or
            hashlib.sha256((output / "direct-cold.png").read_bytes()).hexdigest() != HOME_SHA256):
        raise RuntimeError("directly forged record did not cold-boot to Home")
    direct_directory = run(output / "direct-directory.txt", str(sender), str(bundle),
        str(direct_flash), str(output / "direct-directory.cbor"), "UNUSED",
        str(output / "direct-directory.state"), "--app-directory")
    if "BOOTMARK type=15 archived=true" not in direct_directory:
        raise RuntimeError("directly forged record was not listed after cold boot")

    outside_program = output / "OUTSIDE.py"
    run(output / "outside-build.txt", "python", str(ROOT / "tools/build.py"),
        str(ROOT / "payload/flash_direct_probe.S"), "--output", str(outside_program))
    outside_flash = output / "outside.flash"
    shutil.copyfile(baseline, outside_flash)
    outside_state = output / "outside-sent.state"
    run(output / "outside-send.txt", str(sender), str(bundle), str(outside_flash),
        str(outside_program), "DIRECT", str(outside_state))
    outside_screenshot = output / "outside-result.png"
    outside_trace = run(output / "outside-trace.txt", str(cli), "run", str(bundle),
        "--flash-file", str(outside_flash), "--load-state", str(outside_state),
        "--keys", KEYS, "--max-cycles", "650000000",
        "--screenshot", str(outside_screenshot))
    if ("resets: 0" not in outside_trace or "stop: cycle-limit" not in outside_trace
            or outside_flash.read_bytes()[16 + OUTSIDE_TARGET:16 + OUTSIDE_TARGET + 4] != b"\xff" * 4
            or hashlib.sha256(outside_screenshot.read_bytes()).hexdigest() != OUTSIDE_RESULT_SHA256):
        raise RuntimeError("lower flash writer did not reject the out-of-Archive target")

    # Changing the Python record's internal type byte alone is insufficient to
    # create an App record. Reproduce this through the guest writer as well.
    if record[:6] != b"\x01\x00\x00\x00\x01\x11":
        raise RuntimeError("unexpected Python Archive data prefix")
    type_probe_record = bytearray(record)
    type_probe_record[5] = 0x0B
    type_probe_encoded = "\n".join(
        "    .byte " + ",".join(f"0x{byte:02x}" for byte in type_probe_record[i:i + 16])
        for i in range(0, len(type_probe_record), 16))
    type_probe_asm = direct_template.replace("@TARGET@", f"0x{original_start:08x}")
    type_probe_asm = type_probe_asm.replace("@SIZE@", str(len(type_probe_record)))
    type_probe_asm = type_probe_asm.replace("@RECORD_BYTES@", type_probe_encoded)
    type_probe_source = output / "type11-probe.S"
    type_probe_source.write_text(type_probe_asm, encoding="utf-8")
    type_probe_program = output / "TYPE11.py"
    run(output / "type11-build.txt", "python", str(ROOT / "tools/build.py"),
        str(type_probe_source), "--output", str(type_probe_program))
    type_probe_flash = output / "type11.flash"
    shutil.copyfile(baseline, type_probe_flash)
    type_probe_state = output / "type11-sent.state"
    run(output / "type11-send.txt", str(sender), str(bundle), str(type_probe_flash),
        str(type_probe_program), "TYPE11", str(type_probe_state))
    type_probe_trace = run(output / "type11-trace.txt", str(cli), "run", str(bundle),
        "--flash-file", str(type_probe_flash), "--load-state", str(type_probe_state),
        "--keys", KEYS, "--max-cycles", "650000000")
    if "resets: 0" not in type_probe_trace or "stop: cycle-limit" not in type_probe_trace:
        raise RuntimeError("type-byte probe did not finish normally")
    if type_probe_flash.read_bytes()[16 + original_start:16 + HEADER + 44] != type_probe_record:
        raise RuntimeError("type-byte probe record was not written exactly")
    type_probe_cold = run(output / "type11-cold.txt", str(cli), "run", str(bundle),
        "--flash-file", str(type_probe_flash), "--max-cycles", "700000000",
        "--screenshot", str(output / "type11-cold.png"))
    if ("resets: 0" not in type_probe_cold or
            hashlib.sha256((output / "type11-cold.png").read_bytes()).hexdigest() != HOME_SHA256):
        raise RuntimeError("type-byte probe did not cold-boot to Home")
    type_probe_listing = subprocess.run(
        [str(sender), str(bundle), str(type_probe_flash), str(output / "type11-directory.cbor"),
         "UNUSED", str(output / "type11-directory.state"), "--app-directory"],
        cwd=ROOT, capture_output=True, text=True, timeout=120)
    type_probe_report = type_probe_listing.stdout + type_probe_listing.stderr
    (output / "type11-directory.txt").write_text(type_probe_report, encoding="utf-8")
    if type_probe_listing.returncode == 0 or 'Remote("CN")' not in type_probe_report:
        raise RuntimeError("type-byte probe did not produce the expected directory rejection")

    # External CBOR App type 11 maps to internal record type 18. Test a
    # consistent header/data type change through the native Archive writer.
    # The body is still Python data, so this tests discovery, not execution.
    app_probe_record = bytearray(record)
    header_offset = HEADER - original_start
    if app_probe_record[header_offset + 12] != 0x11:
        raise RuntimeError("unexpected Python Archive header type")
    app_probe_record[5] = 0x12
    app_probe_record[header_offset + 12] = 0x12
    app_probe_encoded = "\n".join(
        "    .byte " + ",".join(f"0x{byte:02x}" for byte in app_probe_record[i:i + 16])
        for i in range(0, len(app_probe_record), 16))
    app_probe_asm = direct_template.replace("@TARGET@", f"0x{original_start:08x}")
    app_probe_asm = app_probe_asm.replace("@SIZE@", str(len(app_probe_record)))
    app_probe_asm = app_probe_asm.replace("@RECORD_BYTES@", app_probe_encoded)
    app_probe_source = output / "app-record-probe.S"
    app_probe_source.write_text(app_probe_asm, encoding="utf-8")
    app_probe_program = output / "APPRECORD.py"
    run(output / "app-record-build.txt", "python", str(ROOT / "tools/build.py"),
        str(app_probe_source), "--output", str(app_probe_program))
    app_probe_flash = output / "app-record.flash"
    shutil.copyfile(baseline, app_probe_flash)
    app_probe_state = output / "app-record-sent.state"
    run(output / "app-record-send.txt", str(sender), str(bundle), str(app_probe_flash),
        str(app_probe_program), "APPREC", str(app_probe_state))
    app_probe_trace = run(output / "app-record-trace.txt", str(cli), "run", str(bundle),
        "--flash-file", str(app_probe_flash), "--load-state", str(app_probe_state),
        "--keys", KEYS, "--max-cycles", "650000000")
    if "resets: 0" not in app_probe_trace or "stop: cycle-limit" not in app_probe_trace:
        raise RuntimeError("App record probe did not finish normally")
    if app_probe_flash.read_bytes()[16 + original_start:16 + HEADER + 44] != app_probe_record:
        raise RuntimeError("App record probe was not written exactly")
    app_probe_cold = run(output / "app-record-cold.txt", str(cli), "run", str(bundle),
        "--flash-file", str(app_probe_flash), "--max-cycles", "700000000",
        "--screenshot", str(output / "app-record-cold.png"))
    app_cold_home = ("resets: 0" in app_probe_cold and
                     hashlib.sha256((output / "app-record-cold.png").read_bytes()).hexdigest()
                     == HOME_SHA256)
    if not app_cold_home:
        raise RuntimeError("forged App-type record did not cold-boot to stock Home")
    app_marker_at = original_start + marker_offset
    app_watch_flash = output / "app-record-watch.flash"
    shutil.copyfile(app_probe_flash, app_watch_flash)
    app_source_watch = run(output / "app-record-source-watch.txt", str(cli), "run",
                           str(bundle), "--flash-file", str(app_watch_flash),
                           "--max-cycles", "700000000", "--watch-read",
                           f"{app_marker_at:08x}..{app_marker_at + len(SOURCE_MARKER):08x}")
    if "stop: cycle-limit" not in app_source_watch or "resets: 0" not in app_source_watch:
        raise RuntimeError("forged App-type record read the Python source marker")
    app_probe_listing = subprocess.run(
        [str(sender), str(bundle), str(app_probe_flash), str(output / "app-record-directory.cbor"),
         "UNUSED", str(output / "app-record-directory.state"), "--app-directory"],
        cwd=ROOT, capture_output=True, text=True, timeout=120)
    app_probe_report = app_probe_listing.stdout + app_probe_listing.stderr
    (output / "app-record-directory.txt").write_text(app_probe_report, encoding="utf-8")
    if app_probe_listing.returncode or "BOOTMARK" in app_probe_report:
        raise RuntimeError("forged App-type record unexpectedly appeared in user directory")
    app_export_flash = output / "app-record-export.flash"
    shutil.copyfile(app_probe_flash, app_export_flash)
    app_export = subprocess.run(
        [str(sender), str(bundle), str(app_export_flash), str(output / "app-record-export.8ek2"),
         "BOOTMARK", str(output / "app-record-export.state"), "--app-export"],
        cwd=ROOT, capture_output=True, text=True, timeout=120)
    app_export_report = app_export.stdout + app_export.stderr
    (output / "app-record-export.txt").write_text(app_export_report, encoding="utf-8")
    if app_export.returncode == 0 or 'Remote("CN")' not in app_export_report:
        raise RuntimeError("forged App-type record export did not return CN")

    result = {"guest_forged_record": True, "fake_header_vma": f"0x{FAKE_HEADER:08x}",
              "fake_data_vma": f"0x{fake_start:08x}", "copied_record_bytes": len(record),
              "wrap_offset": f"0x{offset:08x}", "listed_after_cold_boot": True,
              "cold_boot_home": True, "source_read_during_cold_boot": False,
              "direct_forge_without_oversized_record": True,
              "direct_record_vma": f"0x{original_start:08x}",
              "direct_listed_after_cold_boot": True,
              "direct_writer_outside_archive_refused": True,
              "type_byte_11_alone_rejected_by_directory": True,
              "consistent_internal_app_type_18": {
                  "cold_boot_home": app_cold_home,
                  "directory_response": ("listed" if app_probe_listing.returncode == 0 else
                                         "CN" if 'Remote("CN")' in app_probe_report else
                                         "other error"),
                  "directory_has_bootmark": False,
                  "python_source_read_during_cold_boot": False,
                  "app_export_response": "CN",
              },
              "evidence_dir": str(output),
              "scope": "guest Archive write on disposable emulator flash; no hardware or boot code execution"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
