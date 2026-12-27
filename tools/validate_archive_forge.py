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
import tempfile

from audit_launcher_registry import ROOT, audit
from validate_archive_wrap import HOME_SHA256, KEYS, run


HEADER = 0x00FFFFD4
FAKE_HEADER = HEADER - 44
TEMPLATE = ROOT / "payload/archive_forge_record.S.in"
SOURCE_MARKER = b"EVO_FORGED_ARCHIVE_MARKER"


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
    result = {"guest_forged_record": True, "fake_header_vma": f"0x{FAKE_HEADER:08x}",
              "fake_data_vma": f"0x{fake_start:08x}", "copied_record_bytes": len(record),
              "wrap_offset": f"0x{offset:08x}", "listed_after_cold_boot": True,
              "cold_boot_home": True, "source_read_during_cold_boot": False,
              "evidence_dir": str(output),
              "scope": "guest Archive write on disposable emulator flash; no hardware or boot code execution"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
